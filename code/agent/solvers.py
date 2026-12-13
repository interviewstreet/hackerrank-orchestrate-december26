"""Eligibility checks and one allocator per rule family. All arithmetic lives here."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from itertools import combinations

from . import textrules
from .data import Case, Pair, Store, meets

_SPANISH = re.compile("[áéíóúñ¿¡]")


@dataclass
class Decision:
    allocations: list[tuple[Pair, float]] = field(default_factory=list)
    unallocated: float = 0.0
    excluded: dict = field(default_factory=dict)      # (ad, scope) -> reason
    projections: dict = field(default_factory=dict)   # (ad, scope) -> projected figures
    notes: list[str] = field(default_factory=list)
    bundle: dict | None = None
    worst_case: dict | None = None
    trail: list = field(default_factory=list)         # optimization steps, in the order taken


def key(pair: Pair) -> tuple[str, str]:
    return pair.ad_id, pair.scope_id


def unit_value(case: Case, pair: Pair) -> float | None:
    """Net contribution per qualifying outcome before media."""
    request, spec = case.request, case.spec
    incentive = float(request["incentive_cost_usd"] or 0)
    if spec["family"] == "full_budget_net":
        value = textrules.contribution(pair.finance["reason"]) if pair.finance else None
    elif "ad_values" in spec:
        value = spec["ad_values"].get(pair.ad_id)
    else:
        value = float(request["outcome_value_usd"]) if request["outcome_value_usd"] else None
    return None if value is None else value - incentive


def apply_worst_case(store: Store, case: Case, decision: Decision) -> None:
    """Treat unresolved checks as failures for the delivery whose audit is still open."""
    rule = case.spec.get("worst_case")
    if not rule:
        return
    for pair in case.pairs:
        spanish = bool(_SPANISH.search(store.ads[pair.ad_id]["ad_copy"] or ""))
        if pair.secondary_status == "pending" and (rule["language"] != "es" or spanish):
            limit = float(case.request["secondary_limit_pct"])
            cohort, seen = rule["cohort"], rule["observed"]
            pair.numerator, pair.denominator = seen + rule["unresolved"], cohort
            pair.secondary_status = "projected"
            decision.worst_case = {"pair": key(pair), "best": 100 * seen / cohort,
                                   "worst": 100 * pair.numerator / cohort,
                                   "tolerated": math.floor(limit * cohort / 100 + 1e-9) - seen,
                                   "unresolved": rule["unresolved"]}


def blocker(store: Store, case: Case, pair: Pair, gates: dict) -> str | None:
    """Why this ad and scope cannot be funded, or None if it can."""
    request, spec = case.request, case.spec
    cap = pair.cap["max_spend_usd"] if pair.cap else None
    if pair.scope["max_spend_usd"] == 0:
        return "the scope has a zero spend cap"
    if cap == 0 or (pair.cap and pair.cap["remaining_capacity"] == 0):
        return "the ad has no remaining room in this scope"
    if pair.outcome_status != "confirmed":
        return f"the qualifying count is {pair.outcome_status}"
    if not pair.outcomes:
        return "the settled qualifying count is zero"
    if pair.secondary_status in ("pending", "unavailable"):
        return f"the secondary result is {pair.secondary_status}"
    if not meets(pair.rate, request["secondary_operator"], float(request["secondary_limit_pct"])):
        return "the secondary limit is missed"
    if spec.get("zero_metric"):
        for delivery_id in pair.delivery_ids:
            metrics = sorted({r["metric"] for r in store.secondary.get(delivery_id, [])
                              if spec["zero_metric"] in r["metric"]} - {request["secondary_metric"]})
            rows = [store.secondary_at(delivery_id, m, request["as_of"]) for m in metrics]
            if not rows or any(r is None or r["numerator"] != 0 for r in rows):
                return "the separate zero-misroute check is not clean"
    if pair.outcomes < spec.get("min_outcomes", 0):
        return f"it has fewer than {spec['min_outcomes']} confirmed outcomes"
    gate = gates.get(key(pair))
    if gate is not None and not gate["passes"]:
        return "the delivered creative does not meet the placement condition"
    return None


def _capacity_cap(pair: Pair) -> float:
    if not pair.cap:
        return math.inf
    cap = pair.cap["max_spend_usd"] if pair.cap["max_spend_usd"] is not None else math.inf
    if pair.cap["remaining_capacity"] is not None and pair.cost_per_outcome:
        cap = min(cap, math.floor(pair.cap["remaining_capacity"] * pair.cost_per_outcome * 100) / 100)
    return cap


def solve(store: Store, case: Case, gates: dict) -> Decision:
    decision = Decision()
    budget = float(case.request["budget_usd"])
    apply_worst_case(store, case, decision)
    for pair in case.pairs:
        reason = blocker(store, case, pair, gates)
        if reason:
            decision.excluded[key(pair)] = reason
    candidates = [p for p in case.pairs if key(p) not in decision.excluded]
    family = case.spec["family"]
    if family not in ("greedy", "block", "full_budget_net", "bundle"):
        raise ValueError(f"unsupported allocation family {family!r}")
    if family == "bundle":
        _bundle(case, decision, budget)
    elif family in ("block", "full_budget_net"):
        _single_booking(case, decision, candidates, budget, family)
    else:
        _greedy(case, decision, candidates, budget)
    decision.unallocated = round(budget - sum(usd for _, usd in decision.allocations), 2)
    return decision


def _greedy(case: Case, decision: Decision, candidates: list[Pair], budget: float) -> None:
    objective = case.request["objective"]
    if objective not in ("net_value", "max_confirmed_outcomes", "cost_per_outcome"):
        raise ValueError(f"unsupported objective {objective!r}")
    ranked = []
    for pair in candidates:
        if objective == "net_value":
            value = unit_value(case, pair)
            if value is None:
                decision.excluded[key(pair)] = "no signed contribution value applies"
                continue
            net = pair.outcomes * value - pair.spend
            if net <= 0:
                decision.excluded[key(pair)] = "its historical net value is not positive"
                continue
            order = (-net / pair.spend,)
        elif objective == "max_confirmed_outcomes":
            order = (-pair.outcomes, pair.cost_per_outcome)
        else:
            order = (pair.cost_per_outcome,)
        ranked.append((order, pair.ad_id, pair.scope_id, pair))
    shared = case.spec.get("shared_cap")
    used_scope: dict[str, float] = {}
    left, shared_left = budget, shared["usd"] if shared else math.inf
    for *_, pair in sorted(ranked, key=lambda r: r[:3]):
        scope_cap = pair.scope["max_spend_usd"]
        room = min(left, (scope_cap if scope_cap is not None else math.inf) - used_scope.get(pair.scope_id, 0),
                   _capacity_cap(pair), shared_left if shared and pair.ad_id in shared["ads"] else math.inf)
        room = round(room, 2)
        decision.trail.append({"ad": pair.ad_id, "scope": pair.scope_id, "money_left": round(left, 2),
                               "takes": max(room, 0)})
        if room <= 0:
            continue
        decision.allocations.append((pair, room))
        used_scope[pair.scope_id] = used_scope.get(pair.scope_id, 0) + room
        left -= room
        if shared and pair.ad_id in shared["ads"]:
            shared_left -= room


def _single_booking(case: Case, decision: Decision, candidates: list[Pair], budget: float, family: str) -> None:
    options = []
    for pair in candidates:
        note = pair.quote if family == "block" else pair.finance
        if not note:
            decision.excluded[key(pair)] = "there is no signed quote for this booking"
            continue
        price = note["max_spend_usd"]
        projected = math.floor(pair.outcomes * price / pair.spend + 1e-9)
        figures = {"price": price, "projected": projected, "note": note["limit_id"]}
        if family == "full_budget_net":
            value = unit_value(case, pair)
            figures["unit_value"] = round(value, 2)
            figures["net"] = round(projected * value - price, 2)
        decision.projections[key(pair)] = figures
        scope_cap = pair.scope["max_spend_usd"]
        if price > budget or (scope_cap is not None and price > scope_cap):
            decision.excluded[key(pair)] = "the full quoted block exceeds the budget or scope cap"
        elif family == "full_budget_net" and figures["net"] <= 0:
            decision.excluded[key(pair)] = "the projected net value is not positive"
        else:
            rank = -figures["net"] if family == "full_budget_net" else -projected
            options.append(((rank, price), pair.ad_id, pair.scope_id, pair, price))
    decision.trail += [{"ad": p.ad_id, "scope": p.scope_id, "price": price}
                       for _, _, _, p, price in sorted(options, key=lambda o: o[:3])]
    if options:
        *_, pair, price = min(options, key=lambda o: o[:3])
        decision.allocations.append((pair, price))


def _bundle(case: Case, decision: Decision, budget: float) -> None:
    request = case.request
    limit = float(request["secondary_limit_pct"])
    market_cap = case.spec.get("per_market_cap")
    pairs = {(p.ad_id, p.scope["region"]): p for p in case.pairs}
    best, evaluated = None, []
    options = case.spec["bundle"]
    for size in range(1, len(options) + 1):
        for chosen in combinations(options, size):
            legs = [leg for option in chosen for leg in option["legs"]]
            if len({(g["ad"], g["market"]) for g in legs}) != len(legs):
                continue  # overlapping options cannot be bought together
            names = " + ".join(o["name"] for o in chosen)
            spend = sum(g["usd"] for g in legs)
            orders = sum(g["orders"] for g in legs)
            installs = sum(g["installs"] for g in legs)
            bad = sum(g["uninstalls"] for g in legs)
            rate = 100 * bad / installs
            feasible = spend <= budget and rate <= limit + 1e-9
            for leg in legs:
                pair = pairs.get((leg["ad"], leg["market"]))
                if pair is None:
                    feasible = False
                    continue
                market_spend = sum(g["usd"] for g in legs if g["market"] == leg["market"])
                cap = min(pair.scope["max_spend_usd"], _capacity_cap(pair))
                feasible &= market_spend <= cap + 1e-9
                if market_cap:
                    same = [g for g in legs if g["market"] == leg["market"]]
                    feasible &= 100 * sum(g["uninstalls"] for g in same) / sum(g["installs"] for g in same) <= market_cap
            evaluated.append({"option": names, "spend": spend, "orders": orders, "uninstalls": bad,
                              "installs": installs, "rate": round(rate, 2), "feasible": bool(feasible)})
            if feasible and (best is None or (-orders, spend) < best[0]):
                best = ((-orders, spend), evaluated[-1], legs)
    decision.bundle = {"evaluated": evaluated, "chosen": best[1] if best else None}
    if best:
        for leg in best[2]:
            decision.allocations.append((pairs[(leg["ad"], leg["market"])], float(leg["usd"])))
