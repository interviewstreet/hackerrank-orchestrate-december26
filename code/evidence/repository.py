from __future__ import annotations

import csv
import logging
import sqlite3
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class RetrievalError(RuntimeError):
    """A required database or query could not be read."""


class MissingDatabaseError(RetrievalError): pass
class MissingTableError(RetrievalError): pass
class QueryExecutionError(RetrievalError): pass


class Repository:
    DB_FILES = {
        "scopes": "case_scopes.sqlite", "ads": "ads.sqlite", "deliveries": "delivery_report.sqlite",
        "outcomes": "outcome_reports.sqlite", "secondary": "secondary_reports.sqlite",
        "ab_tests": "ab_tests.sqlite", "video": "video_segment_metrics.sqlite",
        "ad_limits": "ad_limits.sqlite",
    }
    TABLES = {"scopes":"case_scopes", "ads":"ads", "deliveries":"delivery_report",
              "outcomes":"outcome_reports", "secondary":"secondary_reports", "ab_tests":"ab_tests",
              "video":"video_segment_metrics", "ad_limits":"ad_limits"}

    def __init__(self, root: Path):
        self.root = Path(root)
        self.dataset = self.root / "dataset"
        with (self.dataset / "marketing_requests.csv").open(encoding="utf-8-sig", newline="") as f:
            self.requests = {r["case_id"]: r for r in csv.DictReader(f)}
        # Worked-example requests share the same evidence stores but are not part
        # of the scored request file. Include them as retrieval inputs for audits.
        sample_path = self.dataset / "sample_marketing_requests.csv"
        if sample_path.exists():
            with sample_path.open(encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    self.requests.setdefault(row["case_id"], row)
        self.briefs = self._load_briefs()
        self._columns: dict[str, set[str]] = {}

    def _load_briefs(self) -> dict[str, dict[str, Any]]:
        result = {}
        for path in sorted((self.dataset / "campaign_briefs").glob("*.md")):
            text = path.read_text(encoding="utf-8")
            import re
            match = re.search(r"\*\*Campaign ID\*\*\s*`([^`]+)`", text, re.I)
            if match:
                result[match.group(1)] = {"campaign_id": match.group(1), "filename": path.name, "text": text}
        return result

    def _connect(self, key: str) -> sqlite3.Connection:
        if key not in self.DB_FILES:
            raise ValueError(f"Unknown database key: {key}")
        path = (self.dataset / self.DB_FILES[key]).resolve()
        if self.dataset.resolve() not in path.parents:
            raise ValueError("Database path escaped dataset root")
        if not path.is_file():
            raise MissingDatabaseError(f"Required database is missing: {path}")
        try:
            con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
            table = self.TABLES[key]
            if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                con.close()
                raise MissingTableError(f"Required table {table!r} is missing from {path.name}")
            return con
        except RetrievalError:
            raise
        except sqlite3.Error as exc:
            raise RetrievalError(f"Cannot open {path.name}: {exc}") from exc

    def _query(self, key: str, sql: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
        con = self._connect(key)
        con.row_factory = sqlite3.Row
        try:
            result = [dict(row) for row in con.execute(sql, params)]
            logger.debug("retrieval database=%s rows=%d sql=%s", key, len(result), sql.split()[0:3])
            return result
        except sqlite3.Error as exc:
            raise QueryExecutionError(f"Query failed in {self.DB_FILES[key]}: {exc}; SQL={sql!r}") from exc
        finally:
            con.close()

    def columns(self, key: str) -> set[str]:
        if key not in self._columns:
            table = self.TABLES[key]
            self._columns[key] = {r["name"] for r in self._query(key, f'PRAGMA table_info("{table}")', ())}
        return self._columns[key]

    def scopes_by_case(self, case_id: str) -> list[dict[str, Any]]:
        if not case_id or not isinstance(case_id, str): raise ValueError("case_id must be a non-empty string")
        return self._query("scopes", "SELECT * FROM case_scopes WHERE case_id=? ORDER BY scope_id", (case_id,))

    def deliveries_by_scope(self, scope_id: str) -> list[dict[str, Any]]:
        if not scope_id or not isinstance(scope_id, str): raise ValueError("scope_id must be a non-empty string")
        return self._query("deliveries", "SELECT * FROM delivery_report WHERE scope_id=? ORDER BY delivery_date, delivery_id", (scope_id,))

    def ads_by_ids(self, ad_ids: list[str]) -> list[dict[str, Any]]:
        return self._query("ads", "SELECT * FROM ads WHERE ad_id IN (" + ",".join("?" for _ in ad_ids) + ") ORDER BY ad_id", tuple(ad_ids)) if ad_ids else []

    def ads_by_campaign(self, campaign_id: str) -> list[dict[str, Any]]:
        if not campaign_id or not isinstance(campaign_id, str):
            raise ValueError("campaign_id must be a non-empty string")
        return self._query("ads", "SELECT * FROM ads WHERE campaign_id=? ORDER BY ad_id", (campaign_id,))

    def records_by_delivery(self, key: str, delivery_id: str) -> list[dict[str, Any]]:
        if key not in {"outcomes", "secondary", "video"}: raise ValueError(f"Unsupported report family: {key}")
        if not delivery_id or not isinstance(delivery_id, str): raise ValueError("delivery_id must be a non-empty string")
        table = self.TABLES[key]
        return self._query(key, f'SELECT * FROM "{table}" WHERE delivery_id=? ORDER BY 1', (delivery_id,))

    def experiments_for_deliveries(self, delivery_ids: list[str]) -> list[dict[str, Any]]:
        return self._query("ab_tests", "SELECT * FROM ab_tests WHERE delivery_id IN (" + ",".join("?" for _ in delivery_ids) + ") ORDER BY comparison_id, arm_id, delivery_id", tuple(delivery_ids)) if delivery_ids else []

    def limits_for(self, scope_id: str, ad_id: str) -> list[dict[str, Any]]:
        return self._query("ad_limits", "SELECT * FROM ad_limits WHERE scope_id=? AND ad_id=? ORDER BY reported_on, limit_id", (scope_id, ad_id))

    def all_ad_limits(self) -> list[dict[str, Any]]:
        """Read the small ad-limit relation once for efficient case-level matching."""
        return self._query("ad_limits", "SELECT * FROM ad_limits ORDER BY scope_id, ad_id, effective_on, reported_on, limit_id", ())
