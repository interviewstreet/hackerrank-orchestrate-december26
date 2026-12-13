"""Reads the dataset and returns only what was known at a request's cutoff.

Use `Dataset.case()` to get records. It applies the cutoff, so later steps never
need to think about future records.
"""

from __future__ import annotations

import csv
import sqlite3
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

Row = dict[str, Any]

AFTER_CUTOFF = "published after the cutoff"
DELIVERED_AFTER_CUTOFF = "delivered after the cutoff"
NOT_IN_FORCE = "published, but not in force at the cutoff"

# table name -> the column that identifies a record
TABLES = {
    "ads": "ad_id",
    "case_scopes": "scope_id",
    "delivery_report": "delivery_id",
    "outcome_reports": "report_id",
    "secondary_reports": "report_id",
    "ad_limits": "limit_id",
    "ab_tests": "comparison_id",
    "video_segment_metrics": "segment_report_id",
}


class DatasetError(ValueError):
    """The dataset is missing something the agent needs."""


@dataclass(frozen=True)
class HiddenRecord:
    """A record the agent may not use. It holds no values, so nothing can leak."""

    source_id: str
    table: str
    reason: str
    is_peer: bool


@dataclass(frozen=True)
class Delivery:
    """One delivery with its ad, its placement and the reports known at the cutoff."""

    row: Row
    ad: Row
    scope: Row
    outcomes: list[Row]
    secondary: list[Row]
    limits: list[Row]
    tests: list[Row]
    segments: list[Row]

    @property
    def id(self) -> str:
        return self.row["delivery_id"]


@dataclass(frozen=True)
class Case:
    """Everything known about one request at its cutoff.

    `hidden` is for the trace and the evaluator only. Never send it to Claude.
    """

    request: Row
    scopes: list[Row]
    deliveries: list[Delivery]
    peers: list[Delivery]
    hidden: list[HiddenRecord] = field(repr=False)

    @property
    def id(self) -> str:
        return self.request["case_id"]


def read_table(dataset: Path, name: str) -> list[Row]:
    """Read one table. The file is opened read-only, so it cannot be changed."""
    path = dataset / f"{name}.sqlite"
    if not path.is_file():
        raise DatasetError(f"Missing dataset file: {path.name}")
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute(f'SELECT * FROM "{name}"')]
    finally:
        connection.close()


def read_requests(path: Path) -> dict[str, Row]:
    """Read a request file, keeping its order."""
    with path.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    requests = {row["case_id"]: row for row in rows}
    if len(requests) != len(rows):
        raise DatasetError(f"Repeated case_id in {path.name}")
    return requests


def media_files(ad: Row) -> list[str]:
    """Return the ad's media paths. Carousel cards keep their order."""
    return [line.strip() for line in ad["media_path"].splitlines() if line.strip()]


def hidden_reason(table: str, row: Row, as_of: str) -> str | None:
    """Say why a record cannot be used at the cutoff, or return None if it can.

    Dates are ISO text (YYYY-MM-DD), so comparing the text compares the dates.
    """
    if table == "delivery_report":
        return DELIVERED_AFTER_CUTOFF if row["delivery_date"] > as_of else None
    if row["reported_on"] > as_of:
        return AFTER_CUTOFF
    if table == "ad_limits" and row["effective_on"] > as_of:
        return NOT_IN_FORCE
    return None


def _group(rows: Iterable[Row], *keys: str) -> dict[Any, list[Row]]:
    groups: dict[Any, list[Row]] = defaultdict(list)
    for row in rows:
        groups[row[keys[0]] if len(keys) == 1 else tuple(row[key] for key in keys)].append(row)
    return dict(groups)


class Dataset:
    """The whole dataset, linked together and ready for lookups."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.scored = read_requests(folder / "marketing_requests.csv")
        self.samples = read_requests(folder / "sample_marketing_requests.csv")
        if shared := self.scored.keys() & self.samples.keys():
            raise DatasetError(f"Requests in both files: {sorted(shared)}")

        tables = {name: read_table(folder, name) for name in TABLES}
        self.ads = {row["ad_id"]: row for row in tables["ads"]}
        self._scopes = {row["scope_id"]: row for row in tables["case_scopes"]}
        self._scopes_by_case = _group(tables["case_scopes"], "case_id")
        self._deliveries_by_scope = _group(tables["delivery_report"], "scope_id")
        self._limits = _group(tables["ad_limits"], "scope_id", "ad_id")
        self._reports = {
            name: _group(tables[name], "delivery_id")
            for name in ("outcome_reports", "secondary_reports", "ab_tests", "video_segment_metrics")
        }
        self._peers_by_campaign: dict[str, list[Row]] = defaultdict(list)
        for row in tables["delivery_report"]:
            ad = self.ads[row["ad_id"]]
            if ad["ad_source"] == "peer":
                self._peers_by_campaign[ad["campaign_id"]].append(row)

    def request(self, case_id: str) -> Row:
        request = self.scored.get(case_id) or self.samples.get(case_id)
        if request is None:
            raise DatasetError(f"Unknown case_id: {case_id}")
        return request

    def case(self, case_id: str) -> Case:
        """Return the records for one request, without anything from the future."""
        request = self.request(case_id)
        as_of = request["as_of"]
        hidden: dict[tuple[str, str], HiddenRecord] = {}

        def usable(table: str, rows: list[Row], is_peer: bool) -> list[Row]:
            kept = []
            for row in rows:
                reason = hidden_reason(table, row, as_of)
                if reason is None:
                    kept.append(row)
                else:
                    source_id = row[TABLES[table]]
                    hidden[table, source_id] = HiddenRecord(source_id, table, reason, is_peer)
            return kept

        def build(rows: list[Row], is_peer: bool) -> list[Delivery]:
            def reports(table: str, row: Row) -> list[Row]:
                return usable(table, self._reports[table].get(row["delivery_id"], []), is_peer)

            def limits(row: Row) -> list[Row]:
                return usable("ad_limits", self._limits.get((row["scope_id"], row["ad_id"]), []), is_peer)

            return [
                Delivery(
                    row=row,
                    ad=self.ads[row["ad_id"]],
                    scope=self._scopes[row["scope_id"]],
                    outcomes=reports("outcome_reports", row),
                    secondary=reports("secondary_reports", row),
                    limits=limits(row),
                    tests=reports("ab_tests", row),
                    segments=reports("video_segment_metrics", row),
                )
                for row in usable("delivery_report", rows, is_peer)
            ]

        scopes = self._scopes_by_case.get(case_id, [])
        own = [row for scope in scopes for row in self._deliveries_by_scope.get(scope["scope_id"], [])]
        return Case(
            request=request,
            scopes=scopes,
            deliveries=build(own, is_peer=False),
            peers=build(self._peers_by_campaign.get(request["campaign_id"], []), is_peer=True),
            hidden=list(hidden.values()),
        )
