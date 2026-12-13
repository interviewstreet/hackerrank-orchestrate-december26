"""The evaluator's own view of the dataset.

Nothing here comes from the agent's data or calculation code. If both made the same
mistake in shared code, no check could find it.
"""

from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any

Row = dict[str, Any]
KEYS = {
    "case_scopes": "scope_id",
    "ad_limits": "limit_id",
    "ads": "ad_id",
    "delivery_report": "delivery_id",
    "outcome_reports": "report_id",
    "secondary_reports": "report_id",
    "ab_tests": "comparison_id",
    "video_segment_metrics": "segment_report_id",
}


@dataclass
class Placement:
    """One client ad in one placement, with all of its deliveries up to the cutoff."""

    ad_id: str
    scope: Row
    deliveries: list[Row] = field(default_factory=list)
    outcomes: dict[str, Row | None] = field(default_factory=dict)  # delivery -> report in force
    secondary: dict[str, Row | None] = field(default_factory=dict)
    limit: Row | None = None

    @property
    def key(self) -> tuple[str, str]:
        return self.ad_id, self.scope["scope_id"]

    @property
    def spend(self) -> Fraction:
        return sum((Fraction(str(row["spend_usd"])) for row in self.deliveries), Fraction(0))

    @property
    def count(self) -> int | None:
        """Qualifying outcomes of all deliveries. None if one of them is open or missing."""
        counts = [row["count"] if row else None for row in self.outcomes.values()]
        return None if None in counts else sum(counts)

    @property
    def rate(self) -> tuple[int, int] | None:
        """Numerator and denominator of the limited metric, or None if it is not settled."""
        rows = list(self.secondary.values())
        if any(row is None or row["numerator"] is None or not row["denominator"] for row in rows):
            return None
        return sum(row["numerator"] for row in rows), sum(row["denominator"] for row in rows)

    @property
    def caps(self) -> list[Fraction]:
        values = [self.scope["max_spend_usd"], self.limit["max_spend_usd"] if self.limit else None]
        return [Fraction(str(value)) for value in values if value is not None]


@dataclass
class CaseRecords:
    request: Row
    scopes: dict[str, Row]
    placements: dict[tuple[str, str], Placement]
    usable: dict[str, tuple[str, Row]]  # every record the plan may cite: ID -> (table, row)
    future: set[str]  # records of this case that did not exist at the cutoff
    tests: dict[str, list[Row]]
    ads: dict[str, Row]

    @property
    def id(self) -> str:
        return self.request["case_id"]


def passes(rate: tuple[int, int], request: Row) -> bool:
    """Compare a rate with the client's limit, without any rounding."""
    bad, total = rate
    percent, limit = Fraction(bad * 100, total), Fraction(request["secondary_limit_pct"])
    return percent <= limit if request["secondary_operator"] == "<=" else percent >= limit


def is_signed(row: Row) -> bool:
    """A rolling dashboard export is a provisional count, not a confirmed one."""
    return "dashboard export" not in (row["measurement_definition"] or "").lower()


class Records:
    def __init__(self, dataset: Path) -> None:
        self.dataset = dataset
        self.tables = {name: self._table(name) for name in KEYS}
        self.scored = self._requests("marketing_requests.csv")
        self.samples = self._requests("sample_marketing_requests.csv")
        self.ads = {row["ad_id"]: row for row in self.tables["ads"]}
        self.briefs = {path.name: path.read_text(encoding="utf-8") for path in (dataset / "campaign_briefs").glob("*.md")}

    def _table(self, name: str) -> list[Row]:
        link = sqlite3.connect(f"{(self.dataset / f'{name}.sqlite').resolve().as_uri()}?mode=ro", uri=True)
        try:
            cursor = link.execute(f"SELECT * FROM {name}")
            names = [column[0] for column in cursor.description]
            return [dict(zip(names, values)) for values in cursor]
        finally:
            link.close()

    def _requests(self, name: str) -> dict[str, Row]:
        with (self.dataset / name).open(encoding="utf-8", newline="") as source:
            return {row["case_id"]: row for row in csv.DictReader(source)}

    def brief(self, campaign_id: str) -> tuple[str, str]:
        """Return the file name and text of the campaign's brief."""
        found = [(name, text) for name, text in self.briefs.items() if f"`{campaign_id}`" in text]
        if len(found) != 1:
            raise ValueError(f"{len(found)} briefs found for {campaign_id}")
        return found[0]

    def case(self, case_id: str) -> CaseRecords:
        request = self.scored.get(case_id) or self.samples[case_id]
        cutoff = request["as_of"]
        own = {row["scope_id"]: row for row in self.tables["case_scopes"] if row["case_id"] == case_id}
        campaign_ads = {ad_id: ad for ad_id, ad in self.ads.items() if ad["campaign_id"] == request["campaign_id"]}
        peers = {ad_id for ad_id, ad in campaign_ads.items() if ad["ad_source"] == "peer"}
        usable: dict[str, tuple[str, Row]] = {}
        future: set[str] = set()

        def sort(table: str, rows: list[Row]) -> list[Row]:
            """Split records by the cutoff and return the usable ones."""
            kept = []
            for row in rows:
                dates = [row[name] for name in ("delivery_date", "reported_on", "effective_on") if row.get(name)]
                if any(date > cutoff for date in dates):
                    future.add(row[KEYS[table]])
                else:
                    usable[row[KEYS[table]]] = (table, row)
                    kept.append(row)
            return kept

        usable[case_id] = ("request", request)
        usable |= {scope_id: ("case_scopes", row) for scope_id, row in own.items()}
        deliveries = sort(
            "delivery_report",
            [row for row in self.tables["delivery_report"] if row["scope_id"] in own or row["ad_id"] in peers],
        )
        ids = {row["delivery_id"] for row in deliveries}
        reports = {
            table: sort(table, [row for row in self.tables[table] if row["delivery_id"] in ids])
            for table in ("outcome_reports", "secondary_reports", "ab_tests", "video_segment_metrics")
        }
        limits = sort("ad_limits", [row for row in self.tables["ad_limits"] if row["scope_id"] in own])
        all_scopes = {row["scope_id"]: row for row in self.tables["case_scopes"]}
        placements: dict[tuple[str, str], Placement] = {}
        for row in deliveries:
            ad = self.ads[row["ad_id"]]
            usable[ad["ad_id"]] = ("ads", ad)
            if row["scope_id"] not in own:
                usable[row["scope_id"]] = ("case_scopes", all_scopes[row["scope_id"]])
                continue
            if ad["ad_source"] == "peer":
                continue
            place = placements.setdefault(
                (row["ad_id"], row["scope_id"]), Placement(row["ad_id"], own[row["scope_id"]])
            )
            place.deliveries.append(row)
            name = row["delivery_id"]
            final = [
                item
                for item in reports["outcome_reports"]
                if item["delivery_id"] == name and item["event"] == request["success_event"] and is_signed(item)
                and item["stage"] == "outcome"
            ]  # fmt: skip
            audits = [
                item
                for item in reports["secondary_reports"]
                if item["delivery_id"] == name and item["metric"] == request["secondary_metric"]
            ]
            place.outcomes[name] = max(final, key=lambda item: item["reported_on"], default=None)
            place.secondary[name] = max(audits, key=lambda item: item["reported_on"], default=None)
        for place in placements.values():
            notes = [row for row in limits if (row["ad_id"], row["scope_id"]) == place.key]
            place.limit = max(notes, key=lambda row: (row["effective_on"], row["reported_on"]), default=None)
        tests: dict[str, list[Row]] = {}
        for row in reports["ab_tests"]:
            tests.setdefault(row["comparison_id"], []).append(row)
        return CaseRecords(request, own, placements, usable, future, tests, campaign_ads)
