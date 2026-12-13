"""The `get_performance` tool: the numbers behind every funding decision.

Code does all the arithmetic here. Each number keeps the ID of the record it came
from. Values stay unrounded, so limit checks are exact. Round only for display.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from fractions import Fraction

from .data import Case, DatasetError, Delivery, Row

CONFIRMED = "confirmed"
PENDING = "pending"
UNAVAILABLE = "unavailable"
PARTIAL = "partial_window"

UNITS = {"cost_per_outcome": "USD", "net_value": "USD", "max_confirmed_outcomes": "count"}

# A rolling dashboard export is not a signed count, even when it is the newest report.
UNSIGNED_WORDING = "dashboard export"
NOT_SIGNED = "dashboard export, not a signed count"
REPLACED = "replaced by a later report"

# Wordings that mark a step count as incomplete, or as a claim nobody signed
PARTIAL_WORDINGS = ("partial export", "final day is incomplete", "only the first six hours")
UNSIGNED_STEP_WORDINGS = ("planning deck", "dashboard", "provisional")


@dataclass(frozen=True)
class Count:
    """A reported count. `value` is None when the result is pending or unavailable."""

    event: str
    value: int | None
    status: str
    source_id: str | None
    settles_on: str | None = None
    definition: str | None = None


@dataclass(frozen=True)
class Rate:
    """A secondary metric. `meets_limit` is None when the evidence cannot settle it."""

    metric: str
    numerator: int | None
    denominator: int | None
    status: str
    source_id: str | None
    window_days: int | None = None
    settles_on: str | None = None
    meets_limit: bool | None = None

    @property
    def percent(self) -> Fraction | None:
        if self.status != CONFIRMED:
            return None
        return Fraction(100 * self.numerator, self.denominator)


@dataclass(frozen=True)
class Limit:
    """The ad's own cap in force at the cutoff."""

    source_id: str
    max_spend_usd: float | None
    remaining_capacity: int | None
    note: str


@dataclass(frozen=True)
class Ignored:
    """An earlier or unsigned report that was not used."""

    source_id: str
    reason: str


@dataclass(frozen=True)
class Result:
    """One delivery: where the ad ran, what happened, and what may be spent on it."""

    delivery_id: str
    ad_id: str
    scope: Row
    is_peer: bool
    spend_usd: float
    impressions: int
    clicks: int
    steps: list[Count]
    unsigned_counts: list[Count]  # deck and dashboard claims: explain them, never rely on them
    outcome: Count
    primary_name: str
    primary_value: Fraction | None
    primary_status: str
    secondary: Rate
    other_rates: list[Rate]
    limit: Limit | None
    ignored: list[Ignored]

    @property
    def scope_id(self) -> str:
        return self.scope["scope_id"]

    @property
    def can_be_funded(self) -> bool:
        """Only the client's own ads in eligible placements can receive money."""
        return not self.is_peer and self.scope["eligible"] == 1


def _exact(number: float | str) -> Fraction:
    """Turn 0.1 into exactly 1/10, so sums and limits have no rounding noise."""
    return Fraction(str(number))


def meets(percent: Fraction, operator: str, limit: float | str) -> bool:
    """Check a rate against its limit. A rate exactly at the limit passes."""
    if operator == "<=":
        return percent <= _exact(limit)
    if operator == ">=":
        return percent >= _exact(limit)
    raise DatasetError(f"Unknown limit operator: {operator!r}")


def primary_value(
    objective: str, outcomes: int, spend_usd: float, unit_value: Fraction | None, incentive: Fraction
) -> Fraction | None:
    """Calculate the client's main metric, or None if it has no usable value."""
    if objective == "cost_per_outcome":
        return _exact(spend_usd) / outcomes if outcomes else None
    if objective == "max_confirmed_outcomes":
        return Fraction(outcomes)
    if objective == "net_value":
        return None if unit_value is None else outcomes * (unit_value - incentive) - _exact(spend_usd)
    raise DatasetError(f"Unknown objective: {objective!r}")


def _pick_outcome(rows: list[Row], event: str) -> tuple[Count, list[Ignored]]:
    """Choose the latest report that is not an unsigned dashboard export."""
    ignored = []
    valid = []
    for row in rows:
        if UNSIGNED_WORDING in (row["measurement_definition"] or "").lower():
            ignored.append(Ignored(row["report_id"], NOT_SIGNED))
        else:
            valid.append(row)
    if not valid:
        return Count(event, None, UNAVAILABLE, None), ignored

    valid.sort(key=lambda row: row["reported_on"])
    ignored += [Ignored(row["report_id"], REPLACED) for row in valid[:-1]]
    return _count(valid[-1]), ignored


def _split_steps(rows: list[Row]) -> tuple[list[Count], list[Count]]:
    """Separate real steps, such as clicks and installs, from unsigned claims."""
    steps, unsigned = [], []
    for row in rows:
        text = (row["measurement_definition"] or "").lower()
        count = _count(row)
        if any(wording in text for wording in PARTIAL_WORDINGS):
            steps.append(replace(count, status=PARTIAL))
        elif any(wording in text for wording in UNSIGNED_STEP_WORDINGS):
            unsigned.append(count)
        else:
            steps.append(count)
    return steps, unsigned


def _count(row: Row) -> Count:
    return Count(
        event=row["event"],
        value=row["count"],
        status=PENDING if row["count"] is None else CONFIRMED,
        source_id=row["report_id"],
        settles_on=row["settles_on"],
        definition=row["measurement_definition"],
    )


def _pick_rate(
    rows: list[Row], metric: str, operator: str | None = None, limit: str | None = None
) -> tuple[Rate, list[Ignored]]:
    """Use the latest report. If it is pending, an older number is out of date."""
    if not rows:
        return Rate(metric, None, None, UNAVAILABLE, None), []
    rows = sorted(rows, key=lambda row: row["reported_on"])
    row = rows[-1]
    if row["numerator"] is None:
        status = PENDING
    else:
        status = CONFIRMED if row["denominator"] else UNAVAILABLE
    passed = None
    if status == CONFIRMED and operator is not None:
        passed = meets(Fraction(100 * row["numerator"], row["denominator"]), operator, limit)
    rate = Rate(
        metric=metric,
        numerator=row["numerator"],
        denominator=row["denominator"],
        status=status,
        source_id=row["report_id"],
        window_days=row["window_days"],
        settles_on=row["settles_on"],
        meets_limit=passed,
    )
    return rate, [Ignored(old["report_id"], REPLACED) for old in rows[:-1]]


def _pick_limit(rows: list[Row]) -> Limit | None:
    if not rows:
        return None
    row = max(rows, key=lambda row: (row["effective_on"], row["reported_on"]))
    return Limit(row["limit_id"], row["max_spend_usd"], row["remaining_capacity"], row["reason"])


def measure(delivery: Delivery, request: Row, unit_value: Fraction | None = None) -> Result:
    """Calculate one delivery's results against the request's goal and limit.

    The goal comes from the request, which wins if the brief names another one.
    """
    is_peer = delivery.ad["ad_source"] == "peer"
    event = request["success_event"]
    final = [row for row in delivery.outcomes if row["stage"] == "outcome"]
    if not is_peer and any(row["event"] != event for row in final):
        raise DatasetError(f"{delivery.id} reports an outcome other than {event}")
    outcome, ignored = _pick_outcome(final, event)

    if unit_value is None and request["outcome_value_usd"]:
        unit_value = _exact(request["outcome_value_usd"])
    value = None
    status = outcome.status
    if outcome.status == CONFIRMED:
        value = primary_value(
            request["objective"],
            outcome.value,
            delivery.row["spend_usd"],
            unit_value,
            _exact(request["incentive_cost_usd"] or 0),
        )
        status = CONFIRMED if value is not None else UNAVAILABLE

    by_metric: dict[str, list[Row]] = {}
    for row in delivery.secondary:
        by_metric.setdefault(row["metric"], []).append(row)
    secondary, replaced = _pick_rate(
        by_metric.pop(request["secondary_metric"], []),
        request["secondary_metric"],
        request["secondary_operator"],
        request["secondary_limit_pct"],
    )
    ignored += replaced
    other_rates = []
    for metric, rows in by_metric.items():
        rate, replaced = _pick_rate(rows, metric)
        other_rates.append(rate)
        ignored += replaced

    steps, unsigned = _split_steps([row for row in delivery.outcomes if row["stage"] == "funnel"])
    return Result(
        delivery_id=delivery.id,
        ad_id=delivery.ad["ad_id"],
        scope=delivery.scope,
        is_peer=is_peer,
        spend_usd=delivery.row["spend_usd"],
        impressions=delivery.row["impressions"],
        clicks=delivery.row["clicks"],
        steps=steps,
        unsigned_counts=unsigned,
        outcome=outcome,
        primary_name=request["objective"],
        primary_value=value,
        primary_status=status,
        secondary=secondary,
        other_rates=other_rates,
        limit=_pick_limit(delivery.limits),
        ignored=ignored,
    )


def get_performance(case: Case, unit_values: Mapping[str, Fraction] | None = None) -> list[Result]:
    """Agent tool: one result per client delivery, using only what was known at the cutoff.

    `unit_values` holds signed values per ad, for requests that price each ad separately.
    """
    values = unit_values or {}
    return [measure(item, case.request, values.get(item.ad["ad_id"])) for item in case.deliveries]


def get_peer_performance(case: Case) -> list[Result]:
    """Agent tool: peer results, for ideas and careful benchmarks only. Never fundable."""
    return [measure(item, case.request) for item in case.peers]


def metrics_entry(result: Result, request: Row) -> Row:
    """Format a result as one `decision_metrics_json` entry, rounded to two decimals."""

    def shown(value: Fraction | None) -> float | None:
        return None if value is None else round(float(value), 2)

    limit = float(request["secondary_limit_pct"])
    return {
        "ad_variant_id": result.ad_id,
        "scope": {"scope_id": result.scope_id},
        "spend_usd": result.spend_usd,
        "qualifying_outcomes": result.outcome.value,
        "primary": {
            "name": result.primary_name,
            "value": shown(result.primary_value),
            "unit": UNITS[result.primary_name],
            "status": result.primary_status,
        },
        "secondary": {
            "name": result.secondary.metric,
            "value": shown(result.secondary.percent),
            "unit": "percent",
            "status": result.secondary.status,
            "operator": request["secondary_operator"],
            "limit": int(limit) if limit.is_integer() else limit,
            "meets_limit": result.secondary.meets_limit,
        },
    }
