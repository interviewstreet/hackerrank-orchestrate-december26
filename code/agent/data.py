"""Retrieval tools: everything here is read-only and filtered to the request's as_of date."""
from __future__ import annotations

import csv
import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field

from . import config, textrules

# Rows that describe demand, drafts or attribution rather than the settled qualifying count.
_NOT_AUTHORITATIVE = re.compile(
    r"^Operational dashboard|^Dashboard placeholder|^Planning deck|^Provisional browser-session")


def _rows(db: str, sql: str) -> list[dict]:
    connection = sqlite3.connect(f"file:{(config.DATASET / db).as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in connection.execute(sql)]
    finally:
        connection.close()


def _index(rows: list[dict], column: str) -> dict:
    grouped: dict = defaultdict(list)
    for row in rows:
        grouped[row[column]].append(row)
    return grouped


def read_requests(name: str = "marketing_requests.csv") -> list[dict]:
    with open(config.DATASET / name, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


class Store:
    def __init__(self) -> None:
        self.scopes = _index(_rows("case_scopes.sqlite", "SELECT * FROM case_scopes"), "case_id")
        deliveries = _rows("delivery_report.sqlite", "SELECT * FROM delivery_report ORDER BY delivery_id")
        self.deliveries = {d["delivery_id"]: d for d in deliveries}
        self.by_scope = _index(deliveries, "scope_id")
        self.outcomes = _index(_rows("outcome_reports.sqlite", "SELECT * FROM outcome_reports"), "delivery_id")
        self.secondary = _index(_rows("secondary_reports.sqlite", "SELECT * FROM secondary_reports"), "delivery_id")
        self.limits = _index(_rows("ad_limits.sqlite", "SELECT * FROM ad_limits"), "scope_id")
        tests = _rows("ab_tests.sqlite", "SELECT * FROM ab_tests ORDER BY comparison_id, arm_id, delivery_id")
        self.tests = _index(tests, "comparison_id")
        self.test_of = _index(tests, "delivery_id")
        self.segments = _index(_rows("video_segment_metrics.sqlite",
                                     "SELECT * FROM video_segment_metrics ORDER BY segment_start_ms"), "delivery_id")
        self.ads = {a["ad_id"]: a for a in _rows("ads.sqlite", "SELECT * FROM ads")}

    def brief(self, campaign_id: str) -> str:
        for path in sorted((config.DATASET / "campaign_briefs").glob("*.md")):
            text = path.read_text(encoding="utf-8")
            if f"`{campaign_id}`" in text:
                return text
        return ""

    def outcome(self, delivery_id: str, event: str, as_of: str) -> dict | None:
        rows = [r for r in self.outcomes.get(delivery_id, []) if r["event"] == event and r["reported_on"] <= as_of
                and not _NOT_AUTHORITATIVE.search(r["measurement_definition"] or "")]
        return max(rows, key=lambda r: (r["reported_on"], r["report_id"])) if rows else None

    def secondary_at(self, delivery_id: str, metric: str, as_of: str) -> dict | None:
        rows = [r for r in self.secondary.get(delivery_id, []) if r["metric"] == metric and r["reported_on"] <= as_of]
        return max(rows, key=lambda r: (r["reported_on"], r["report_id"])) if rows else None

    def served_window(self, delivery_id: str, as_of: str) -> tuple[int, int] | None:
        rows = [s for s in self.segments.get(delivery_id, []) if s["reported_on"] <= as_of]
        if not rows:
            return None
        return min(s["segment_start_ms"] for s in rows), max(s["segment_end_ms"] for s in rows)


@dataclass
class Pair:
    """One ad in one scope: pooled history plus the limits that apply at the cutoff."""
    ad_id: str
    scope: dict
    delivery_ids: list[str] = field(default_factory=list)
    spend: float = 0.0
    outcomes: int | None = None
    outcome_status: str = "unavailable"
    outcome_reports: list[str] = field(default_factory=list)
    numerator: int | None = None
    denominator: int | None = None
    secondary_status: str = "unavailable"
    secondary_reports: list[str] = field(default_factory=list)
    settles_on: str | None = None
    window: tuple[int, int] | None = None
    cap: dict | None = None
    requirement: dict | None = None
    quote: dict | None = None
    finance: dict | None = None
    offers: list[dict] = field(default_factory=list)

    @property
    def scope_id(self) -> str:
        return self.scope["scope_id"]

    @property
    def rate(self) -> float | None:
        if self.numerator is None or not self.denominator:
            return None
        return 100.0 * self.numerator / self.denominator

    @property
    def cost_per_outcome(self) -> float | None:
        return self.spend / self.outcomes if self.outcomes else None


def meets(rate: float | None, operator: str, limit: float) -> bool | None:
    if operator not in ("<=", ">="):
        raise ValueError(f"unsupported secondary operator {operator!r}")
    if rate is None:
        return None
    return rate <= limit + 1e-9 if operator == "<=" else rate >= limit - 1e-9


def _latest_limit(rows: list[dict]) -> dict | None:
    if not rows:
        return None
    # Latest effective note wins; a signed note outranks a provisional one dated the same day.
    return max(rows, key=lambda r: (r["effective_on"], r["reason"].startswith(("Signed", "Current")), r["limit_id"]))


@dataclass
class Case:
    request: dict
    spec: dict
    scopes: list[dict]
    pairs: list[Pair]
    all_pairs: list[Pair]

    @property
    def eligible_scopes(self) -> list[dict]:
        return [s for s in self.scopes if s["eligible"]]


def build_case(store: Store, request: dict) -> Case:
    as_of = request["as_of"]
    spec = textrules.parse_request(request)
    scopes = sorted(store.scopes.get(request["case_id"], []), key=lambda s: s["scope_id"])
    pairs: list[Pair] = []
    for scope in scopes:
        grouped: dict[str, list[dict]] = defaultdict(list)
        for delivery in store.by_scope.get(scope["scope_id"], []):
            if delivery["delivery_date"] <= as_of:
                grouped[delivery["ad_id"]].append(delivery)
        notes = [n for n in store.limits.get(scope["scope_id"], [])
                 if n["effective_on"] <= as_of and n["reported_on"] <= as_of]
        for ad_id, deliveries in grouped.items():
            pair = Pair(ad_id=ad_id, scope=scope)
            _pool(store, pair, deliveries, request)
            by_kind: dict[str, list[dict]] = defaultdict(list)
            for note in notes:
                if note["ad_id"] == ad_id:
                    by_kind[textrules.limit_kind(note["reason"])].append(note)
            # Every note that is not a future proposal carries a spend ceiling, except quotes.
            pair.cap = _latest_limit([n for k in ("cap", "requirement", "test_offer") for n in by_kind[k]])
            pair.requirement = _latest_limit(by_kind["requirement"])
            signed = [n for n in by_kind["block_quote"] if n["reason"].startswith("Signed")]
            pair.quote = _latest_limit(signed)
            pair.finance = _latest_limit(by_kind["finance"])
            pair.offers = sorted(by_kind["test_offer"], key=lambda n: (n["effective_on"], n["limit_id"]))
            pairs.append(pair)
    eligible = [p for p in pairs if p.scope["eligible"]]
    return Case(request=request, spec=spec, scopes=scopes, pairs=eligible, all_pairs=pairs)


def _pool(store: Store, pair: Pair, deliveries: list[dict], request: dict) -> None:
    as_of = request["as_of"]
    counts, parts, states = [], [], []
    for delivery in sorted(deliveries, key=lambda d: d["delivery_id"]):
        delivery_id = delivery["delivery_id"]
        pair.delivery_ids.append(delivery_id)
        pair.spend += delivery["spend_usd"]
        outcome = store.outcome(delivery_id, request["success_event"], as_of)
        if outcome:
            pair.outcome_reports.append(outcome["report_id"])
        counts.append(outcome["count"] if outcome else None)
        states.append("unavailable" if outcome is None else "pending" if outcome["count"] is None else "confirmed")
        check = store.secondary_at(delivery_id, request["secondary_metric"], as_of)
        if check:
            pair.secondary_reports.append(check["report_id"])
            pair.settles_on = check["settles_on"] or pair.settles_on
        parts.append(check)
        window = store.served_window(delivery_id, as_of)
        if window:
            pair.window = window if not pair.window else (min(pair.window[0], window[0]), max(pair.window[1], window[1]))
    if all(s == "confirmed" for s in states):
        pair.outcomes, pair.outcome_status = sum(counts), "confirmed"
    else:
        pair.outcome_status = "pending" if "pending" in states else "unavailable"
    if all(c is not None and c["numerator"] is not None for c in parts):
        pair.numerator = sum(c["numerator"] for c in parts)
        pair.denominator = sum(c["denominator"] for c in parts)
        pair.secondary_status = "confirmed" if pair.denominator else "unavailable"
    elif any(c is not None and c["numerator"] is None for c in parts):
        pair.secondary_status = "pending"
