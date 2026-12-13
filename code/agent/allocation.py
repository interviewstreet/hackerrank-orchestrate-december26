"""Splits the request budget. Code decides every dollar, and records why."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import combinations
from math import floor

from . import rules as form
from .data import DatasetError, Row
from .performance import CONFIRMED, PENDING, Result, meets

Placement = tuple[str, str]  # (ad_id, scope_id)


class PlanError(DatasetError):
    """A plan breaks a limit. It must never be written."""


@dataclass(frozen=True)
class Excluded:
    delivery_id: str
    ad_id: str
    scope_id: str
    reason: str


@dataclass(frozen=True)
class Plan:
    """Who gets money, what is left, and why the others were left out."""

    amounts: dict[Placement, Fraction]
    unallocated_usd: Fraction
    ranked: list[Placement] = field(default_factory=list)
    excluded: list[Excluded] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    projections: dict[str, Row] = field(default_factory=dict)
    held: str | None = None  # why nothing is funded, if the request could not be read reliably


def cents(amount: Fraction) -> Fraction:
    """Round down to whole cents, so a cap is never passed by rounding."""
    return Fraction(floor(amount * 100), 100)


def hold(request: Row, results: Sequence[Result], reason: str) -> Plan:
    """Fund nothing, because the conditions of the request are not known for sure."""
    excluded = [Excluded(row.delivery_id, row.ad_id, row.scope_id, reason) for row in results if row.can_be_funded]
    return Plan({}, Fraction(request["budget_usd"]), excluded=excluded, flags=[reason], held=reason)


def _placement(result: Result) -> Placement:
    return result.ad_id, result.scope_id


def _worst_case(result: Result, rules: Sequence[form.Rule]) -> form.WorstCase | None:
    """Return the signed worst case for a pending audit, if there is one."""
    if result.secondary.status != PENDING:
        return None
    return next((rule for rule in form.of_kind(rules, form.WorstCase) if rule.ad_id == result.ad_id), None)


def _exclusion(
    request: Row, result: Result, rules: Sequence[form.Rule], creative: Mapping[Placement, bool | None]
) -> str | None:
    """Say why a result cannot receive money, or return None if it can."""
    if not result.can_be_funded:
        return "peer ad" if result.is_peer else "placement is not eligible"
    if _placement(result) in creative and creative[_placement(result)] is not True:
        failed = creative[_placement(result)] is False
        return "creative does not meet the placement rule" if failed else "creative check is unclear"
    if result.outcome.status != CONFIRMED:
        return f"main result is {result.outcome.status}"
    if not result.outcome.value:
        return "no confirmed outcomes"
    if result.secondary.status == CONFIRMED:
        if not result.secondary.meets_limit:
            return "misses the secondary limit"
    elif worst := _worst_case(result, rules):
        if request["secondary_operator"] != "<=" or worst.total != result.secondary.denominator:
            raise form.RuleError(f"The worst case does not match the audit of {result.ad_id}")
        if not meets(worst.percent, "<=", request["secondary_limit_pct"]):
            return "misses the secondary limit in the worst case"
    else:
        return f"secondary result is {result.secondary.status}"
    for rule in form.of_kind(rules, form.MinimumOutcomes):
        if result.outcome.value < rule.count:
            return f"fewer than {rule.count} confirmed outcomes"
    for rule in form.of_kind(rules, form.OtherLimit):
        rate = next((rate for rate in result.other_rates if rate.metric == rule.metric), None)
        if rate is None or rate.status != CONFIRMED:
            return f"{rule.metric} is not settled"
        if not meets(rate.percent, rule.operator, str(rule.limit_pct)):
            return f"misses the limit on {rule.metric}"
    return None


def _score(result: Result) -> Fraction:
    """Results per dollar for the request's goal. Higher is better."""
    spend = Fraction(str(result.spend_usd))
    if spend == 0:
        raise PlanError(f"{result.delivery_id} has no spend to compare")
    if result.primary_name == "net_value":
        if result.primary_value is None:
            raise PlanError(f"{result.ad_id} needs a signed value per outcome")
        return result.primary_value / spend
    return result.outcome.value / spend


def _headroom(result: Result, request: Row, rules: Sequence[form.Rule]) -> Fraction:
    """How far the secondary result is inside the client's limit."""
    worst = _worst_case(result, rules)
    gap = Fraction(request["secondary_limit_pct"]) - (worst.percent if worst else result.secondary.percent)
    return gap if request["secondary_operator"] == "<=" else -gap


class _Room:
    """Tracks how much each placement can still take."""

    def __init__(self, request: Row, results: Sequence[Result], rules: Sequence[form.Rule]) -> None:
        self.left = Fraction(request["budget_usd"])
        self.scope_cap = {row.scope_id: row.scope["max_spend_usd"] for row in results}
        self.ad_cap = {_placement(row): row.limit.max_spend_usd if row.limit else None for row in results}
        self.shared = form.shared_caps_in_force(rules, request["as_of"])
        self.used: Counter[Placement] = Counter()

    def available(self, placement: Placement) -> Fraction:
        ad_id, scope_id = placement
        room = [self.left]
        # A blank cap means there is no limit at that level.
        if (cap := self.scope_cap[scope_id]) is not None:
            used = sum(amount for (_, scope), amount in self.used.items() if scope == scope_id)
            room.append(Fraction(str(cap)) - used)
        if (cap := self.ad_cap[placement]) is not None:
            room.append(Fraction(str(cap)) - self.used[placement])
        for rule in self.shared:
            if ad_id in rule.ad_ids:
                used = sum(amount for (ad, _), amount in self.used.items() if ad in rule.ad_ids)
                room.append(rule.amount_usd - used)
        return cents(max(min(room), Fraction(0)))

    def take(self, placement: Placement, amount: Fraction) -> None:
        self.used[placement] += amount
        self.left -= amount


def allocate(
    request: Row,
    results: Sequence[Result],
    rules: Sequence[form.Rule] = (),
    creative: Mapping[Placement, bool | None] | None = None,
) -> Plan:
    """Split the budget. `creative` holds True, False or None (unclear) per checked placement."""
    creative = creative or {}
    excluded: list[Excluded] = []
    usable: list[Result] = []
    flags: list[str] = []

    batches = Counter(_placement(row) for row in results if row.can_be_funded)
    for row in results:
        reason = _exclusion(request, row, rules, creative)
        if reason is None and batches[_placement(row)] > 1:
            reason = "several deliveries need a decision on combining them"
            flags.append(f"{row.ad_id} in {row.scope_id}: {reason}")
        if reason is None:
            usable.append(row)
        else:
            excluded.append(Excluded(row.delivery_id, *_placement(row), reason))

    room = _Room(request, results, rules)
    special = [
        kind
        for kind in (form.WholeBlock, form.Reservation, form.BookingOption)
        if form.of_kind(rules, kind)
    ]
    if len(special) > 1:
        raise form.RuleError("A request cannot mix blocks, reservations and booking options")

    projections: dict[str, Row] = {}
    ranked: list[Placement] = []
    if special == [form.BookingOption]:
        projections = _book_options(request, results, rules, creative, room)
    elif special:
        ranked, projections = _book_one(request, usable, rules, room, special[0])
    else:
        ranked = _fill(request, usable, rules, room, excluded, flags)

    plan = Plan(
        amounts={placement: amount for placement, amount in room.used.items() if amount},
        unallocated_usd=room.left,
        ranked=ranked,
        excluded=excluded,
        flags=list(dict.fromkeys(flags)),
        projections=projections,
    )
    check_plan(plan, request, results, rules)
    return plan


def _fill(
    request: Row,
    usable: list[Result],
    rules: Sequence[form.Rule],
    room: _Room,
    excluded: list[Excluded],
    flags: list[str],
) -> list[Placement]:
    """The standard method: fund the best result first, up to each cap."""
    scores = {row.delivery_id: _score(row) for row in usable}
    if request["objective"] == "net_value":
        for row in [row for row in usable if scores[row.delivery_id] <= 0]:
            usable.remove(row)
            excluded.append(Excluded(row.delivery_id, *_placement(row), "does not make a profit"))

    order = sorted(
        usable,
        key=lambda row: (-scores[row.delivery_id], -_headroom(row, request, rules), *_placement(row)),
    )
    for first, second in zip(order, order[1:]):
        if scores[first.delivery_id] == scores[second.delivery_id]:
            flags.append(
                f"tie between {first.ad_id} and {second.ad_id}: "
                "the ad further inside the secondary limit goes first"
            )
    for row in order:
        room.take(_placement(row), room.available(_placement(row)))
    return [_placement(row) for row in order]


def _book_one(
    request: Row, usable: list[Result], rules: Sequence[form.Rule], room: _Room, kind: type[form.Rule]
) -> tuple[list[Placement], dict[str, Row]]:
    """Buy the best whole block or reservation, or nothing."""
    values = form.signed_values(rules)
    incentive = Fraction(request["incentive_cost_usd"] or 0)
    projections: dict[str, Row] = {}
    choices = []
    for row in usable:
        if row.limit is None or row.limit.max_spend_usd is None:
            raise form.RuleError(f"{row.ad_id} has no signed booking price")
        price = Fraction(str(row.limit.max_spend_usd))
        outcomes = floor(price * row.outcome.value / Fraction(str(row.spend_usd)))
        projection: Row = {"price_usd": price, "projected_outcomes": outcomes}
        worth = Fraction(outcomes)
        if kind is form.Reservation:
            if row.ad_id not in values:
                raise form.RuleError(f"{row.ad_id} has no signed value per outcome")
            worth = outcomes * (values[row.ad_id] - incentive) - price
            projection["projected_net_value_usd"] = worth
        projections[row.delivery_id] = projection
        # The block must fit completely. `available` is never above the price, because the price is the cap.
        if worth > 0 and price > 0 and room.available(_placement(row)) == price:
            choices.append((-worth, price, *_placement(row)))
    choices.sort()
    if choices:
        _, price, ad_id, scope_id = choices[0]
        room.take((ad_id, scope_id), price)
    return [(ad_id, scope_id) for _, _, ad_id, scope_id in choices], projections


def _book_options(
    request: Row,
    results: Sequence[Result],
    rules: Sequence[form.Rule],
    creative: Mapping[Placement, bool | None],
    room: _Room,
) -> dict[str, Row]:
    """Compare every allowed combination of fixed packages and book the best one."""
    options = form.of_kind(rules, form.BookingOption)
    names = {option.name for option in options}
    if len(names) != len(options) or any(set(option.overlaps) - names for option in options):
        raise form.RuleError("Booking options need different names and known overlaps")
    fundable = {_placement(row) for row in results if row.can_be_funded}
    projections: dict[str, Row] = {}
    best: tuple[tuple, dict[Placement, Fraction]] | None = None

    for size in range(1, len(options) + 1):
        for combo in combinations(options, size):
            if any(a.name in b.overlaps or b.name in a.overlaps for a, b in combinations(combo, 2)):
                continue
            buys = [buy for option in combo for buy in option.buys]
            amounts: dict[Placement, Fraction] = defaultdict(Fraction)
            for buy in buys:
                amounts[buy.ad_id, buy.scope_id] += buy.amount_usd
            problem = _option_problem(request, rules, buys, amounts, fundable, creative, room)
            outcomes = sum(buy.outcomes for buy in buys)
            price = sum(amounts.values())
            name = " + ".join(option.name for option in combo)
            projections[name] = {"price_usd": price, "projected_outcomes": outcomes, "problem": problem}
            if problem is None and (best is None or (-outcomes, price, name) < best[0]):
                best = (-outcomes, price, name), dict(amounts)
    if best:
        for placement, amount in best[1].items():
            room.take(placement, amount)
    return projections


def _option_problem(
    request: Row,
    rules: Sequence[form.Rule],
    buys: Sequence[form.Buy],
    amounts: Mapping[Placement, Fraction],
    fundable: set[Placement],
    creative: Mapping[Placement, bool | None],
    room: _Room,
) -> str | None:
    if request["objective"] != "max_confirmed_outcomes":
        raise form.RuleError("Booking options are only supported when the goal is the most outcomes")
    if not amounts.keys() <= fundable:
        return "a placement is not eligible"
    if any(creative.get(placement, True) is not True for placement in amounts):
        return "a creative does not meet the placement rule"
    if sum(amounts.values()) > room.left:
        return "over the budget"
    if any(amount > room.available(placement) for placement, amount in amounts.items()):
        return "over a cap"
    by_scope: dict[str, Fraction] = defaultdict(Fraction)
    for (_, scope_id), amount in amounts.items():
        by_scope[scope_id] += amount
    for scope_id, amount in by_scope.items():
        cap = room.scope_cap[scope_id]
        if cap is not None and amount > Fraction(str(cap)):
            return "over a cap"

    def rate(items: Sequence[form.Buy]) -> Fraction | None:
        total = sum(item.denominator for item in items)
        return Fraction(100 * sum(item.numerator for item in items), total) if total else None

    combined = rate(buys)
    if combined is None or not meets(combined, request["secondary_operator"], request["secondary_limit_pct"]):
        return "misses the combined secondary limit"
    for rule in form.of_kind(rules, form.MarketLimit):
        for scope_id in by_scope:
            market = rate([buy for buy in buys if buy.scope_id == scope_id])
            if market is None or not meets(market, request["secondary_operator"], str(rule.limit_pct)):
                return f"{scope_id} misses the limit for each market"
    return None


def check_plan(
    plan: Plan, request: Row, results: Sequence[Result], rules: Sequence[form.Rule] = ()
) -> None:
    """Refuse a plan that breaks the budget, a cap or eligibility."""
    budget = Fraction(request["budget_usd"])
    if sum(plan.amounts.values()) + plan.unallocated_usd != budget:
        raise PlanError("Allocations and unallocated money do not add up to the budget")
    if plan.unallocated_usd < 0:
        raise PlanError("The plan spends more than the budget")

    by_placement = {_placement(row): row for row in results if row.can_be_funded}
    scope_totals: Counter[str] = Counter()
    ad_totals: Counter[str] = Counter()
    for (ad_id, scope_id), amount in plan.amounts.items():
        row = by_placement.get((ad_id, scope_id))
        if row is None:
            raise PlanError(f"{ad_id} in {scope_id} cannot be funded")
        if amount <= 0 or amount != cents(amount):
            raise PlanError(f"{ad_id} has an invalid amount")
        if row.limit and row.limit.max_spend_usd is not None and amount > Fraction(str(row.limit.max_spend_usd)):
            raise PlanError(f"{ad_id} is over its own cap")
        scope_totals[scope_id] += amount
        ad_totals[ad_id] += amount
        cap = row.scope["max_spend_usd"]
        if cap is not None and scope_totals[scope_id] > Fraction(str(cap)):
            raise PlanError(f"{scope_id} is over its cap")
    for rule in form.shared_caps_in_force(rules, request["as_of"]):
        if sum(ad_totals[ad_id] for ad_id in rule.ad_ids) > rule.amount_usd:
            raise PlanError(f"{', '.join(rule.ad_ids)} are over their shared cap")
