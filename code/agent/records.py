"""Machine-readable account of one decision: the evidence read and set aside, and a record for every placement.

Everything here is derived from the data and the solver's own result. No model text and no model reasoning.
"""
from __future__ import annotations

import math

from . import data, solvers
from .data import Case, Pair, Store


def evidence(store: Store, case: Case) -> dict:
    """Which rows the decision could use and which it set aside, with the rule that set each aside."""
    request, as_of = case.request, case.request["as_of"]
    event, metric = request["success_event"], request["secondary_metric"]
    used: dict[str, list[str]] = {"delivery": [], "outcome": [], "secondary": [], "limit": []}
    excluded: list[dict] = []

    def drop(source: str, rule: str) -> None:
        excluded.append({"source_id": source, "rule": rule})

    for scope in case.scopes:
        deliveries = store.by_scope.get(scope["scope_id"], [])
        for delivery in deliveries:
            did = delivery["delivery_id"]
            if delivery["delivery_date"] > as_of:
                drop(did, "delivery after the cutoff")
                continue
            used["delivery"].append(did)
            chosen = store.outcome(did, event, as_of)
            for row in store.outcomes.get(did, []):
                if row["event"] != event:
                    continue
                if row["reported_on"] > as_of:
                    drop(row["report_id"], "outcome reported after the cutoff")
                elif data._NOT_AUTHORITATIVE.search(row["measurement_definition"] or ""):
                    drop(row["report_id"], "not the settled qualifying count")
                elif chosen and row["report_id"] != chosen["report_id"]:
                    drop(row["report_id"], "superseded by a later outcome report")
                else:
                    used["outcome"].append(row["report_id"])
            chosen = store.secondary_at(did, metric, as_of)
            for row in store.secondary.get(did, []):
                if row["metric"] != metric:
                    continue
                if row["reported_on"] > as_of:
                    drop(row["report_id"], "secondary result reported after the cutoff")
                elif chosen and row["report_id"] != chosen["report_id"]:
                    drop(row["report_id"], "superseded by a later secondary report")
                else:
                    used["secondary"].append(row["report_id"])
        applied = {n["limit_id"] for p in case.all_pairs if p.scope_id == scope["scope_id"]
                   for n in (p.cap, p.requirement, p.quote, p.finance, *p.offers) if n}
        for note in store.limits.get(scope["scope_id"], []):
            if note["effective_on"] > as_of or note["reported_on"] > as_of:
                drop(note["limit_id"], "note not yet effective or reported at the cutoff")
            elif note["limit_id"] in applied:
                used["limit"].append(note["limit_id"])
            else:
                drop(note["limit_id"], "superseded, or a future proposal")
        if not scope["eligible"]:
            drop(scope["scope_id"], "market or audience is not eligible for this request")
    return {"used": {k: sorted(set(v)) for k, v in used.items()}, "excluded": excluded}


def _checks(store: Store, case: Case, pair: Pair, gates: dict) -> list[dict]:
    request, spec = case.request, case.spec
    limit, operator = float(request["secondary_limit_pct"]), request["secondary_operator"]
    cap = pair.cap["max_spend_usd"] if pair.cap else None
    found = [
        ("market_and_audience_eligible", bool(pair.scope["eligible"]), pair.scope["scope_id"]),
        ("scope_cap_open", pair.scope["max_spend_usd"] != 0, pair.scope["max_spend_usd"]),
        ("ad_cap_open", not (cap == 0 or (pair.cap and pair.cap["remaining_capacity"] == 0)), cap),
        ("outcome_settled", pair.outcome_status == "confirmed", pair.outcome_status),
        ("outcomes_above_zero", bool(pair.outcomes), pair.outcomes),
        ("secondary_reported", pair.secondary_status in ("confirmed", "projected"), pair.secondary_status),
        ("secondary_within_limit", bool(data.meets(pair.rate, operator, limit)),
         None if pair.rate is None else round(pair.rate, 4)),
    ]
    if spec.get("min_outcomes"):
        found.append(("minimum_outcomes", (pair.outcomes or 0) >= spec["min_outcomes"], spec["min_outcomes"]))
    gate = gates.get(solvers.key(pair))
    if gate is not None:
        found.append(("creative_condition", bool(gate["passes"]), gate.get("evidence")))
    return [{"check": c, "passed": p, "value": v} for c, p, v in found]


def placements(store: Store, case: Case, decision, gates: dict) -> list[dict]:
    """One record per ad and scope with history: why it was funded or not."""
    request, spec = case.request, case.spec
    family = spec["family"]
    funded = {solvers.key(p): usd for p, usd in decision.allocations}
    order = [(p.ad_id, p.scope_id) for p, _ in decision.allocations]
    used = evidence(store, case)["used"]
    records = []
    for pair in case.all_pairs:
        k = solvers.key(pair)
        eligible = bool(pair.scope["eligible"])
        usd = funded.get(k, 0.0) if eligible else 0.0
        checks = _checks(store, case, pair, gates)
        if usd:
            status, reason = "funded", _why_funded(case, pair, decision, order.index(k))
        elif not eligible:
            status, reason = "rejected", "its market or audience is not eligible for this request"
        elif k in decision.excluded:
            status, reason = "rejected", decision.excluded[k]
        else:
            status, reason = "rejected", _why_outranked(case, pair, decision)
        value = solvers.unit_value(case, pair) if request["objective"] == "net_value" or family == "full_budget_net" else None
        record = {
            "ad_id": pair.ad_id, "scope_id": pair.scope_id, "region": pair.scope["region"],
            "status": status, "allocation_usd": usd, "reason": reason,
            "objective": request["objective"], "rule_family": family, "budget_usd": float(request["budget_usd"]),
            "performance": {"spend_usd": round(pair.spend, 2), "outcomes": pair.outcomes,
                            "cost_per_outcome": None if pair.cost_per_outcome is None else round(pair.cost_per_outcome, 4),
                            "net_value_per_outcome": value,
                            "secondary_pct": None if pair.rate is None else round(pair.rate, 4),
                            "secondary_numerator": pair.numerator, "secondary_denominator": pair.denominator},
            "constraints": {"secondary": f"{request['secondary_metric']} {request['secondary_operator']} "
                                         f"{request['secondary_limit_pct']}%",
                            "scope_cap_usd": pair.scope["max_spend_usd"],
                            "ad_cap_usd": pair.cap["max_spend_usd"] if pair.cap else None,
                            "ad_capacity_outcomes": pair.cap["remaining_capacity"] if pair.cap else None,
                            "shared_cap": spec.get("shared_cap") if spec.get("shared_cap")
                            and pair.ad_id in spec["shared_cap"]["ads"] else None},
            "eligibility": checks,
            "binding": _binding(case, pair, usd, decision),
            "alternatives": [f"{p.ad_id} in {p.scope_id}: ${u:g}" for p, u in decision.allocations
                             if solvers.key(p) != k],
            "evidence_refs": sorted(
                [d for d in pair.delivery_ids]
                + [r for r in pair.outcome_reports + pair.secondary_reports]
                + [n["limit_id"] for n in (pair.cap, pair.requirement, pair.quote, pair.finance) if n
                   and n["limit_id"] in used["limit"]]),
            "conformance": {"greedy": "fills in the stated priority order; not a proof of a global optimum",
                            "bundle": "best of every offered bundle combination",
                            }.get(family, "best single quoted booking among all feasible ones"),
            "assumptions": ["the historical rate holds for new spend",
                            "nothing reported after the cutoff is known"],
            "warnings": _warnings(pair),
        }
        records.append(record)
    return records


def creative(recommendations: list[dict], completed: list[dict], condition: str, comparisons: list[dict]) -> list[dict]:
    """The case for each recommendation: what is open, what supports the change, its limits and how to test it."""
    finding = completed[0]["finding"] if completed else None
    test = next((c for c in comparisons if c.get("status") == "proposed"), None)
    records = []
    for item in recommendations:
        keeps = item["element"] in ("signed placement cue", "no change") or item["proposed_change"].startswith("Keep")
        records.append({
            "ad_id": item["ad_variant_id"], "element": item["element"],
            "kind": "preserve" if keeps else "test candidate",
            "problem": finding or "no completed comparison isolates this element, so its effect is unknown",
            "evidence": {"source_id": item.get("source_id"), "reference": item["reference"]},
            "modification": item["proposed_change"], "justification": item["reason"],
            "restrictions": condition or "no signed creative condition applies",
            "validation": "nothing is changed" if keeps else (
                f"proposed comparison {test['comparison_id']}" if test else
                "test this change alone against the served creative before relying on it"),
        })
    return records


def _why_funded(case: Case, pair: Pair, decision, position: int) -> str:
    family = case.spec["family"]
    if family == "bundle":
        return "part of the best feasible bundle"
    if family != "greedy":
        return "the best feasible single quoted booking"
    measure = {"net_value": "net value per dollar", "max_confirmed_outcomes": "confirmed outcomes"}.get(
        case.request["objective"], "cost per outcome")
    return f"passes every check and ranks {position + 1} of the funded placements on {measure}"


def _why_outranked(case: Case, pair: Pair, decision) -> str:
    if case.spec["family"] != "greedy":
        return "another feasible booking ranked higher"
    spent = sum(usd for _, usd in decision.allocations)
    if spent >= float(case.request["budget_usd"]) - 0.005:
        return "passes every check, but higher-ranked placements used the whole budget"
    return "passes every check, but a cap shared with a higher-ranked placement left no room"


def _binding(case: Case, pair: Pair, usd: float, decision) -> list[str]:
    if not usd:
        return []
    found = []
    spent = sum(u for _, u in decision.allocations)
    in_scope = sum(u for p, u in decision.allocations if p.scope_id == pair.scope_id)
    cap = pair.scope["max_spend_usd"]
    if abs(spent - float(case.request["budget_usd"])) < 0.005:
        found.append("budget")
    if cap is not None and abs(in_scope - cap) < 0.005:
        found.append("scope_cap")
    ad_cap = solvers._capacity_cap(pair)
    if not math.isinf(ad_cap) and abs(usd - ad_cap) < 0.005:
        found.append("ad_cap_or_capacity")
    shared = case.spec.get("shared_cap")
    if shared and pair.ad_id in shared["ads"] and abs(
            sum(u for p, u in decision.allocations if p.ad_id in shared["ads"]) - shared["usd"]) < 0.005:
        found.append("shared_cap")
    return found


def _warnings(pair: Pair) -> list[str]:
    found = []
    if pair.outcomes is not None and pair.outcomes < 5:
        found.append("fewer than 5 outcomes: the cost per outcome is very uncertain")
    if pair.denominator is not None and pair.denominator < 30:
        found.append("secondary cohort below 30")
    return found
