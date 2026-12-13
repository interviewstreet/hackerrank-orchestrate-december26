"""The fixed form for special rules that a request or a signed note can add.

Claude fills in the form and quotes the sentence behind each rule. Code validates
the form here and applies it in `allocation.py`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields
from datetime import date
from fractions import Fraction
from typing import Any, TypeVar

from .data import DatasetError


class RuleError(DatasetError):
    """A rule is incomplete, contradictory or not in force."""


def money(value: Any) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise RuleError(f"Not an amount: {value!r}")
    try:
        amount = Fraction(str(value))
    except ValueError:
        raise RuleError(f"Not an amount: {value!r}") from None
    if amount < 0:
        raise RuleError(f"Negative amount: {value!r}")
    return amount


def whole(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RuleError(f"Not a whole count: {value!r}")
    return value


def day(value: Any) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise RuleError(f"Not a date: {value!r}") from None


@dataclass(frozen=True, kw_only=True)
class Rule:
    quote: str
    source_id: str

    def __post_init__(self) -> None:
        if not self.quote.strip() or not self.source_id.strip():
            raise RuleError("A rule needs an exact quote and its source")


@dataclass(frozen=True, kw_only=True)
class MinimumOutcomes(Rule):
    """Fund an ad only with at least this many confirmed outcomes."""

    count: int

    def __post_init__(self) -> None:
        super().__post_init__()
        whole(self.count)


@dataclass(frozen=True, kw_only=True)
class SharedCap(Rule):
    """Several ads share one spending cap. Give each published version as its own rule."""

    ad_ids: tuple[str, ...]
    amount_usd: Fraction
    published_on: str
    effective_on: str

    def __post_init__(self) -> None:
        super().__post_init__()
        if len(set(self.ad_ids)) < 2:
            raise RuleError("A shared cap needs at least two ads")


@dataclass(frozen=True, kw_only=True)
class WholeBlock(Rule):
    """Buy at most one block, at the full amount of the ad's signed cap."""


@dataclass(frozen=True, kw_only=True)
class Reservation(Rule):
    """Full-budget alternatives: buy at most one, and only if it makes a profit."""


@dataclass(frozen=True, kw_only=True)
class SignedValue(Rule):
    """What one qualifying outcome is worth for one ad, before incentives."""

    ad_id: str
    value_usd: Fraction


@dataclass(frozen=True, kw_only=True)
class OtherLimit(Rule):
    """A limit on a second safety metric, on top of the client's main limit."""

    metric: str
    operator: str
    limit_pct: Fraction

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.operator not in ("<=", ">="):
            raise RuleError(f"Unknown operator: {self.operator!r}")


@dataclass(frozen=True)
class Buy:
    """One placement inside a booking option, with its projected counts."""

    ad_id: str
    scope_id: str
    amount_usd: Fraction
    outcomes: int
    numerator: int
    denominator: int


@dataclass(frozen=True, kw_only=True)
class BookingOption(Rule):
    """A fixed package. It cannot be split or combined with the packages it overlaps."""

    name: str
    buys: tuple[Buy, ...]
    overlaps: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        super().__post_init__()
        if not self.buys:
            raise RuleError(f"Booking option {self.name!r} buys nothing")


@dataclass(frozen=True, kw_only=True)
class MarketLimit(Rule):
    """A secondary limit that every funded market must meet on its own."""

    limit_pct: Fraction


@dataclass(frozen=True, kw_only=True)
class WorstCase(Rule):
    """Judge a pending audit by its worst case: every open item is counted against the ad.

    Only valid when a signed source fixes the total and the number of open items.
    """

    ad_id: str
    counted: int
    unresolved: int
    total: int

    def __post_init__(self) -> None:
        super().__post_init__()
        if whole(self.counted) + whole(self.unresolved) > whole(self.total) or self.total == 0:
            raise RuleError("The worst case counts more items than the audit has")

    @property
    def percent(self) -> Fraction:
        return Fraction(100 * (self.counted + self.unresolved), self.total)


@dataclass(frozen=True, kw_only=True)
class TestOnlyIfZero(Rule):
    """Propose a new test for an ad only if its settled count is zero. It does not change the budget."""

    ad_id: str


KINDS: dict[str, type[Rule]] = {
    "minimum_outcomes": MinimumOutcomes,
    "shared_cap": SharedCap,
    "whole_block": WholeBlock,
    "reservation": Reservation,
    "signed_value": SignedValue,
    "other_limit": OtherLimit,
    "booking_option": BookingOption,
    "market_limit": MarketLimit,
    "worst_case": WorstCase,
    "test_only_if_zero": TestOnlyIfZero,
}
R = TypeVar("R", bound=Rule)


def _buy(raw: Mapping[str, Any]) -> Buy:
    _check_names(raw, Buy)
    return Buy(
        ad_id=raw["ad_id"],
        scope_id=raw["scope_id"],
        amount_usd=money(raw["amount_usd"]),
        outcomes=whole(raw["outcomes"]),
        numerator=whole(raw["numerator"]),
        denominator=whole(raw["denominator"]),
    )


CONVERT = {
    "amount_usd": money,
    "value_usd": money,
    "limit_pct": money,
    "published_on": day,
    "effective_on": day,
    "ad_ids": tuple,
    "overlaps": tuple,
    "buys": lambda raw: tuple(_buy(item) for item in raw),
}


def _check_names(raw: Mapping[str, Any], form: type) -> None:
    names = {item.name for item in fields(form)}
    optional = {"overlaps"}
    if missing := names - raw.keys() - optional:
        raise RuleError(f"{form.__name__} is missing {sorted(missing)}")
    if unknown := raw.keys() - names:
        raise RuleError(f"{form.__name__} has unknown fields {sorted(unknown)}")


def parse_rule(raw: Mapping[str, Any]) -> Rule:
    """Turn one filled-in form into a rule, or explain what is wrong with it."""
    values = dict(raw)
    form = KINDS.get(values.pop("kind", None))
    if form is None:
        raise RuleError(f"Unknown kind of rule: {raw.get('kind')!r}")
    _check_names(values, form)
    return form(**{name: CONVERT.get(name, lambda same: same)(value) for name, value in values.items()})


def of_kind(rules: Iterable[Rule], kind: type[R]) -> list[R]:
    return [rule for rule in rules if isinstance(rule, kind)]


def shared_caps_in_force(rules: Iterable[Rule], as_of: str) -> list[SharedCap]:
    """Return the version in force for each group of ads."""
    latest: dict[frozenset[str], SharedCap] = {}
    groups = set()
    for cap in of_kind(rules, SharedCap):
        group = frozenset(cap.ad_ids)
        groups.add(group)
        if max(cap.published_on, cap.effective_on) > as_of:
            continue
        current = latest.get(group)
        dates = (cap.effective_on, cap.published_on)
        if current is None or dates > (current.effective_on, current.published_on):
            latest[group] = cap
    if missing := groups - latest.keys():
        raise RuleError(f"No shared cap is in force on {as_of} for {[sorted(group) for group in missing]}")
    return list(latest.values())


def signed_values(rules: Iterable[Rule]) -> dict[str, Fraction]:
    """Return the signed value per outcome for each ad."""
    values: dict[str, Fraction] = {}
    for rule in of_kind(rules, SignedValue):
        if values.setdefault(rule.ad_id, rule.value_usd) != rule.value_usd:
            raise RuleError(f"Two different signed values for {rule.ad_id}")
    return values
