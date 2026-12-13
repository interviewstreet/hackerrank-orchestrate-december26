"""Read-only access to the supplied campaign corpus.

Every query in this module is cutoff-aware.  The caller supplies ``as_of`` and
only records published on or before that date are considered.  SQLite files are
opened with ``mode=ro`` so a planning run can never mutate the dataset.
"""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

TABLES = (
    "case_scopes",
    "delivery_report",
    "outcome_reports",
    "secondary_reports",
    "ad_limits",
    "ads",
    "ab_tests",
    "video_segment_metrics",
)


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def _latest(rows: Iterable[dict[str, Any]], date_field: str, tie_fields: tuple[str, ...] = ()) -> dict[str, Any] | None:
    """Return the latest row, preferring later dates and then stable IDs."""
    rows = list(rows)
    if not rows:
        return None
    def key(row: dict[str, Any]):
        return (row.get(date_field) or "",) + tuple(str(row.get(f) or "") for f in tie_fields)
    return max(rows, key=key)


@dataclass(frozen=True)
class Brief:
    campaign_id: str
    brand: str
    path: str | None
    text: str


class Corpus:
    """The supplied kickoff corpus.

    ``dataset`` is the directory containing the SQLite files, campaign briefs,
    and media folder.  Connections are read-only and cached for the process.
    """

    def __init__(self, dataset: str | Path):
        self.dataset = Path(dataset).resolve()
        if not self.dataset.is_dir():
            raise FileNotFoundError(f"dataset directory not found: {self.dataset}")
        self._db: dict[str, sqlite3.Connection] = {}
        self._ads: dict[str, dict[str, Any]] | None = None
        self._media_resolutions: dict[str, dict[str, Any]] = {}
        self._briefs: dict[str, Brief] = {}
        self._jsonl_cache: dict[str, list[dict[str, Any]]] = {}

    # ------------------------------------------------------------------ basics
    def db(self, name: str) -> sqlite3.Connection:
        if name not in self._db:
            path = self.dataset / f"{name}.sqlite"
            if not path.is_file():
                raise FileNotFoundError(f"missing dataset table: {path.name}")
            conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            self._db[name] = conn
        return self._db[name]

    def close(self) -> None:
        for conn in self._db.values():
            conn.close()
        self._db.clear()

    def rows(self, table: str, where: str = "", params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        query = f"SELECT * FROM {table}"
        if where:
            query += " WHERE " + where
        return [dict(r) for r in self.db(table).execute(query, params)]

    # ----------------------------------------------------------------- catalog
    @property
    def ads(self) -> dict[str, dict[str, Any]]:
        if self._ads is None:
            self._ads = {r["ad_id"]: r for r in self.rows("ads")}
        return self._ads

    def ad(self, ad_id: str | None) -> dict[str, Any] | None:
        return self.ads.get(ad_id or "")

    def media_files(self, ad_id: str | None) -> list[Path]:
        """Resolve catalog media, or one unambiguous exact-copy sibling asset."""
        ad = self.ad(ad_id)
        if not ad:
            self._media_resolutions[ad_id or ""] = {"method": "ad_not_found", "source_ad_ids": []}
            return []

        def resolve(raw_path: Any, *, require_file: bool) -> list[Path]:
            files: list[Path] = []
            for raw in str(raw_path or "").splitlines():
                raw = raw.strip()
                if not raw:
                    continue
                path = (self.dataset / raw).resolve()
                try:
                    path.relative_to(self.dataset)
                except ValueError:
                    continue
                if not require_file or path.is_file():
                    files.append(path)
            return files

        if ad.get("media_path"):
            files = resolve(ad["media_path"], require_file=False)
            self._media_resolutions[ad_id or ""] = {
                "method": "catalog_path",
                "source_ad_ids": [ad_id],
                "media_paths": [p.relative_to(self.dataset).as_posix() for p in files],
            }
            return files

        normalize = lambda value: " ".join(str(value or "").casefold().split())
        target_copy = normalize(ad.get("ad_copy"))
        target_cta = normalize(ad.get("cta"))
        if not target_copy:
            self._media_resolutions[ad_id or ""] = {
                "method": "no_unique_sibling_match", "source_ad_ids": [], "media_paths": [],
            }
            return []

        matching_siblings = [
            sibling for sibling_id, sibling in self.ads.items()
            if sibling_id != ad_id
            and sibling.get("campaign_id") == ad.get("campaign_id")
            and normalize(sibling.get("brand")) == normalize(ad.get("brand"))
            and sibling.get("ad_source") == ad.get("ad_source")
            and sibling.get("ad_source") != "peer"
            and normalize(sibling.get("ad_copy")) == target_copy
            and normalize(sibling.get("cta")) == target_cta
            and sibling.get("media_path")
        ]
        sibling_paths: dict[Path, set[str]] = {}
        for sibling in matching_siblings:
            for path in resolve(sibling.get("media_path"), require_file=True):
                sibling_paths.setdefault(path, set()).add(str(sibling["ad_id"]))

        if len(sibling_paths) == 1:
            path, source_ids = next(iter(sibling_paths.items()))
            self._media_resolutions[ad_id or ""] = {
                "method": "exact_copy_cta_sibling",
                "source_ad_ids": sorted(source_ids),
                "media_paths": [path.relative_to(self.dataset).as_posix()],
                "basis": "same campaign, brand, source, normalized ad copy, and CTA; matching siblings agree on one existing local asset",
            }
            return [path]

        self._media_resolutions[ad_id or ""] = {
            "method": "ambiguous_sibling_media" if sibling_paths else "no_unique_sibling_match",
            "source_ad_ids": sorted({source for ids in sibling_paths.values() for source in ids}),
            "media_paths": sorted(p.relative_to(self.dataset).as_posix() for p in sibling_paths),
        }
        return []

    def media_resolution(self, ad_id: str | None) -> dict[str, Any]:
        """Explain whether media came from its own path or an exact sibling match."""
        return dict(self._media_resolutions.get(ad_id or "", {"method": "unresolved", "source_ad_ids": []}))

    def brief(self, campaign_id: str) -> Brief:
        if campaign_id in self._briefs:
            return self._briefs[campaign_id]
        folder = self.dataset / "campaign_briefs"
        candidates = sorted(folder.glob("*.md")) if folder.is_dir() else []
        brands = list(dict.fromkeys(
            str(ad.get("brand") or "").strip()
            for ad in self.ads.values()
            if ad.get("campaign_id") == campaign_id and ad.get("ad_source") == "campaign"
        ))
        path = None
        brand = campaign_id
        for candidate_brand in brands:
            slug = re.sub(r"[^a-z0-9]+", "-", candidate_brand.lower()).strip("-")
            for candidate in candidates:
                if re.sub(r"[^a-z0-9]+", "-", candidate.stem.lower()).strip("-") == slug:
                    brand, path = candidate_brand, candidate
                    break
            if path is None:
                for candidate in candidates:
                    try:
                        head = candidate.read_text(encoding="utf-8")[:400].lower()
                    except OSError:
                        continue
                    if candidate_brand.lower() in head:
                        brand, path = candidate_brand, candidate
                        break
            if path is not None:
                break
        if path is None and brands:
            brand = brands[0]
        text = path.read_text(encoding="utf-8") if path else ""
        self._briefs[campaign_id] = Brief(campaign_id, brand, str(path) if path else None, text)
        return self._briefs[campaign_id]

    # ------------------------------------------------------------------ scopes
    def case_scopes(self, case_id: str) -> list[dict[str, Any]]:
        return self.rows("case_scopes", "case_id = ?", (case_id,))

    def eligible_scopes(self, case_id: str) -> list[dict[str, Any]]:
        return [s for s in self.case_scopes(case_id) if int(s.get("eligible") or 0) == 1]

    def scope(self, scope_id: str) -> dict[str, Any] | None:
        rows = self.rows("case_scopes", "scope_id = ?", (scope_id,))
        return rows[0] if rows else None

    def deliveries(self, scope_id: str) -> list[dict[str, Any]]:
        return self.rows(
            "delivery_report",
            "scope_id = ? ORDER BY delivery_date, delivery_id",
            (scope_id,),
        )

    # --------------------------------------------------------------- snapshots
    @staticmethod
    def latest(
        rows: Iterable[dict[str, Any]],
        cutoff: str,
        date_field: str = "reported_on",
        tie_fields: tuple[str, ...] = ("report_id",),
    ) -> dict[str, Any] | None:
        eligible = [r for r in rows if (r.get(date_field) or "") <= cutoff]
        return _latest(eligible, date_field, tie_fields)

    def outcome(self, delivery_id: str, event: str, cutoff: str) -> dict[str, Any] | None:
        rows = self.rows(
            "outcome_reports",
            "delivery_id = ? AND event = ?",
            (delivery_id, event),
        )
        return self.latest(rows, cutoff, "reported_on", ("report_id",))

    def secondary(self, delivery_id: str, metric: str, cutoff: str) -> dict[str, Any] | None:
        rows = self.rows(
            "secondary_reports",
            "delivery_id = ? AND metric = ?",
            (delivery_id, metric),
        )
        return self.latest(rows, cutoff, "reported_on", ("report_id",))

    def secondary_metrics(self, delivery_id: str, cutoff: str) -> dict[str, dict[str, Any]]:
        rows = self.rows("secondary_reports", "delivery_id = ?", (delivery_id,))
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault(row["metric"], []).append(row)
        return {
            metric: value
            for metric, values in grouped.items()
            if (value := self.latest(values, cutoff, "reported_on", ("report_id",)))
        }

    def ad_limit(self, scope_id: str, ad_id: str, cutoff: str) -> dict[str, Any] | None:
        """Latest limit that is both published and effective by the cutoff.

        A limit whose ``effective_on`` is after the decision date is a future
        release and must not constrain today's booking.  ``remaining_capacity``
        is a physical inventory count in this corpus, not a dollar allowance;
        only ``max_spend_usd`` is a spend cap.
        """
        rows = self.rows(
            "ad_limits",
            "scope_id = ? AND ad_id = ?",
            (scope_id, ad_id),
        )
        rows = [
            r for r in rows
            if (r.get("reported_on") or "") <= cutoff and (r.get("effective_on") or "") <= cutoff
        ]
        return _latest(rows, "effective_on", ("reported_on", "limit_id"))

    def ad_limits_all(self, scope_id: str, ad_id: str) -> list[dict[str, Any]]:
        return self.rows(
            "ad_limits",
            "scope_id = ? AND ad_id = ? ORDER BY effective_on, reported_on, limit_id",
            (scope_id, ad_id),
        )

    # ------------------------------------------------------------- comparisons
    def comparisons(self, scope_ids: Iterable[str], cutoff: str) -> dict[str, list[dict[str, Any]]]:
        delivery_map: dict[str, dict[str, Any]] = {}
        for scope_id in scope_ids:
            for delivery in self.deliveries(scope_id):
                delivery_map[delivery["delivery_id"]] = delivery
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in self.rows("ab_tests"):
            if row["delivery_id"] not in delivery_map:
                continue
            if (row.get("reported_on") or "") > cutoff:
                continue
            merged = dict(row)
            merged["delivery"] = delivery_map[row["delivery_id"]]
            grouped.setdefault(row["comparison_id"], []).append(merged)
        return grouped

    def ab_test(self, comparison_id: str) -> dict[str, Any] | None:
        rows = self.rows("ab_tests", "comparison_id = ?", (comparison_id,))
        return rows[0] if rows else None

    # ----------------------------------------------------------- video segments
    def video_segments(self, delivery_id: str, cutoff: str) -> list[dict[str, Any]]:
        rows = [
            r for r in self.rows("video_segment_metrics", "delivery_id = ?", (delivery_id,))
            if (r.get("reported_on") or "") <= cutoff
        ]
        return sorted(rows, key=lambda r: (r.get("segment_start_ms") or 0, r.get("segment_report_id") or ""))

    # ---------------------------------------------------------------- utilities
    def request_context(self, case_id: str) -> dict[str, Any]:
        scopes = self.case_scopes(case_id)
        scopes_by_id = {s["scope_id"]: s for s in scopes}
        deliveries = []
        for scope in scopes:
            for d in self.deliveries(scope["scope_id"]):
                merged = dict(d)
                merged["scope"] = scope
                merged["ad"] = self.ad(d["ad_id"])
                deliveries.append(merged)
        return {"scopes": scopes, "scopes_by_id": scopes_by_id, "deliveries": deliveries}

    def dump_json(self, path: str | Path, payload: Any) -> None:
        Path(path).write_text(
            json.dumps(payload, ensure_ascii=False, indent=1, default=str) + "\n",
            encoding="utf-8",
            newline="\n",
        )
