"""Turns a decision into the output row. All prose here is templated from retrieved values."""
from __future__ import annotations

import json
from datetime import date

from .data import Case, Pair, Store, meets
from .solvers import Decision, key, unit_value

COLUMNS = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
           "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]


def num(value):
    """Integral amounts as ints, everything else to two decimals."""
    if value is None:
        return None
    value = round(float(value), 2)
    return int(value) if value.is_integer() else value


def money(value) -> str:
    value = num(value)
    return f"${value}" if isinstance(value, int) else f"${value:.2f}"


def cell(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def event_name(case: Case) -> str:
    return case.request["success_event"].replace("_", " ")


def metric_name(case: Case) -> str:
    return case.request["secondary_metric"].replace("_", " ")


def limit_text(case: Case) -> str:
    return f"{case.request['secondary_operator']}{float(case.request['secondary_limit_pct']):g}%"


def allocations(decision: Decision) -> list[dict]:
    return [{"ad_variant_id": p.ad_id, "scope": {"scope_id": p.scope_id}, "allocation_usd": num(usd)}
            for p, usd in sorted(decision.allocations, key=lambda a: key(a[0]))]


def metrics(case: Case, decision: Decision) -> list[dict]:
    objective = case.request["objective"]
    limit = float(case.request["secondary_limit_pct"])
    operator = case.request["secondary_operator"]
    rows = []
    for pair in sorted(case.pairs, key=key):
        status = pair.outcome_status
        if objective == "cost_per_outcome":
            value, unit = pair.cost_per_outcome, "USD"
        elif objective == "max_confirmed_outcomes":
            value, unit = pair.outcomes, "count"
        else:
            worth = unit_value(case, pair)
            value = None if worth is None or pair.outcomes is None else pair.outcomes * worth - pair.spend
            unit = "USD"
            if value is None and status == "confirmed":
                status = "unavailable"
        row = {"ad_variant_id": pair.ad_id, "scope": {"scope_id": pair.scope_id}}
        if objective != "cost_per_outcome":
            row.update({"spend_usd": num(pair.spend), "qualifying_outcomes": pair.outcomes})
        row["primary"] = {"name": objective, "value": num(value), "unit": unit, "status": status}
        row["secondary"] = {"name": case.request["secondary_metric"],
                            "value": num(pair.rate) if pair.secondary_status != "pending" else None,
                            "unit": "percent", "status": pair.secondary_status, "operator": operator,
                            "limit": num(limit), "meets_limit": meets(pair.rate, operator, limit)
                            if pair.secondary_status != "pending" else None}
        projection = decision.projections.get(key(pair))
        if projection:
            row["projection"] = {"booking_price_usd": num(projection["price"]),
                                 "projected_outcomes": projection["projected"], "status": "projected"}
            if "net" in projection:
                row["projection"]["projected_net_value_usd"] = num(projection["net"])
        rows.append(row)
    return rows


# ---------------------------------------------------------------- evidence


def evidence(store: Store, case: Case, decision: Decision, gates: dict, comps: list[dict],
             recommendations: list[dict]) -> list[dict]:
    request, as_of = case.request, case.request["as_of"]
    found: dict[str, str] = {}

    def add(source_id: str, detail: str) -> None:
        found.setdefault(source_id, detail)

    add(request["case_id"], f"Budget {money(request['budget_usd'])}, {metric_name(case)} {limit_text(case)}, "
                            f"evidence cutoff {as_of}.")
    for scope in case.scopes:
        if scope["eligible"]:
            cap = "no scope cap" if scope["max_spend_usd"] is None else f"scope cap {money(scope['max_spend_usd'])}"
            add(scope["scope_id"], f"Eligible {scope['channel']} placement in {scope['region']}, {cap}.")
        else:
            add(scope["scope_id"], f"Ineligible scope ({scope['region']}: {scope['audience']}); not funded.")
    for pair in sorted(case.pairs, key=key):
        for delivery_id in pair.delivery_ids:
            d = store.deliveries[delivery_id]
            add(delivery_id, f"{pair.ad_id} ran in {pair.scope['region']} on {d['delivery_date']}, "
                             f"spend {money(d['spend_usd'])}.")
        for report_id in pair.outcome_reports:
            row = next(r for d in pair.delivery_ids for r in store.outcomes.get(d, []) if r["report_id"] == report_id)
            count = "pending" if row["count"] is None else row["count"]
            add(report_id, f"{pair.ad_id} {event_name(case)} count: {count} (reported {row['reported_on']}).")
        for report_id in pair.secondary_reports:
            row = next(r for d in pair.delivery_ids for r in store.secondary.get(d, []) if r["report_id"] == report_id)
            if row["numerator"] is None:
                expected = f", expected {row['settles_on']}" if row["settles_on"] else ""
                add(report_id, f"{pair.ad_id} {metric_name(case)} pending at cutoff{expected}.")
            else:
                add(report_id, f"{pair.ad_id} {metric_name(case)}: {row['numerator']} of {row['denominator']}.")
        for note in (pair.cap, pair.requirement, pair.quote, pair.finance):
            if note:
                add(note["limit_id"], f"{pair.ad_id} account note effective {note['effective_on']}: {note['reason']}")
    if case.spec.get("cta_rate"):
        for pair, _ in decision.allocations:
            for delivery_id in pair.delivery_ids:
                for s in store.segments.get(delivery_id, []):
                    if s["reported_on"] <= as_of:
                        add(s["segment_report_id"], f"{pair.ad_id} segment {s['segment_start_ms']}-{s['segment_end_ms']} ms: "
                                                    f"{s['playbacks_at_start']} starts, {s['cta_clicks']} CTA clicks.")
    for figures in decision.projections.values():
        add(figures["note"], f"Signed booking price {money(figures['price'])}.")
    for comp in comps:
        if comp.get("comparison_id"):
            add(comp["comparison_id"], "Recorded comparison reported by the cutoff.")
            for arm in comp.get("_arms", []):
                for report_id in arm["reports"]:
                    add(report_id, f"Result for {arm['arm']} ({arm['ad']}) in {comp['comparison_id']}.")
        if comp.get("_offer_note"):
            add(comp["_offer_note"], "Signed test slot price, sample and timing.")
    for rec in recommendations:
        add(rec["source_id"], f"Creative detail referenced ({store.ads[rec['source_id']]['brand']}): {rec['reference']}"
            if rec["source_id"] in store.ads else f"Creative detail referenced: {rec['reference']}")
    if case.spec.get("reference_delivery") in store.deliveries:
        d = store.deliveries[case.spec["reference_delivery"]]
        add(d["delivery_id"], f"Reference extract dated {d['delivery_date']}, checked for comparability.")
    return [{"source_id": k, "detail": v} for k, v in found.items()]


# ---------------------------------------------------------------- rationale


def _where(pair: Pair) -> str:
    return f"{pair.ad_id} in {pair.scope['region']}"


def _rate(pair: Pair) -> str:
    return f"{num(pair.rate)}%"


def _funding_sentences(case: Case, decision: Decision) -> list[str]:
    out = []
    family = case.spec["family"]
    for pair, usd in decision.allocations:
        figures = decision.projections.get(key(pair))
        if family == "block":
            out.append(f"Book the signed {money(usd)} block for {_where(pair)}: {pair.outcomes} qualifying outcomes on "
                       f"{money(pair.spend)} project to {figures['projected']}, and {metric_name(case)} of "
                       f"{_rate(pair)} passes {limit_text(case)}.")
        elif family == "full_budget_net":
            out.append(f"Book {money(usd)} on {_where(pair)}: {figures['projected']} projected outcomes at "
                       f"{money(figures['unit_value'])} net contribution less the reservation give "
                       f"{money(figures['net'])}, with {metric_name(case)} at {_rate(pair)} ({limit_text(case)}).")
        elif family == "greedy" and case.request["objective"] == "net_value" and unit_value(case, pair) is not None:
            worth = unit_value(case, pair)
            out.append(f"Put {money(usd)} on {_where(pair)}: {pair.outcomes} {event_name(case)} at {money(worth)} each "
                       f"less {money(pair.spend)} spend gave {money(pair.outcomes * worth - pair.spend)} net, with "
                       f"{metric_name(case)} {_rate(pair)} against {limit_text(case)}.")
        elif family == "greedy":
            out.append(f"Put {money(usd)} on {_where(pair)} ({money(pair.cost_per_outcome)} per {event_name(case)}, "
                       f"{metric_name(case)} {_rate(pair)} against {limit_text(case)}).")
    if family in ("block", "full_budget_net"):
        funded = {key(p) for p, _ in decision.allocations}
        for pair in case.pairs:
            figures = decision.projections.get(key(pair))
            if figures and key(pair) not in funded:
                worth = f", {money(figures['net'])} net" if "net" in figures else ""
                each = f" at {money(figures['unit_value'])} each" if "unit_value" in figures else ""
                out.append(f"The other quote, {money(figures['price'])} for {_where(pair)}, projects "
                           f"{figures['projected']} outcomes{each}{worth} with {metric_name(case)} of "
                           f"{_rate(pair) + '' if pair.rate is not None else 'unknown'}.")
    if family == "full_budget_net":
        incentive = float(case.request["incentive_cost_usd"] or 0)
        out.append(f"Each net figure subtracts the {money(incentive)} per-order incentive from the signed contribution "
                   "and then the reservation price." if incentive else
                   "The request sets no per-order incentive, so only the reservation price is subtracted.")
    if family == "bundle" and decision.bundle["chosen"]:
        best = decision.bundle["chosen"]
        out.append(f"Buy {best['option']}{', each once' if ' + ' in best['option'] else ''}: {best['orders']} qualifying orders for {money(best['spend'])} with a combined "
                   f"{metric_name(case)} of {best['rate']}% against {limit_text(case)}. The other non-overlapping "
                   "options either give fewer orders or break a limit.")
        out.append("Planned counts: " + "; ".join(
            f"{e['option']}: {money(e['spend'])}, {e['orders']} orders, {e['uninstalls']} uninstalls from "
            f"{e['installs']} installs ({num(e['rate'])}%), {'allowed' if e['feasible'] else 'not allowed'}"
            for e in decision.bundle["evaluated"]) + ". Options that buy the same placement are never combined.")
    if not decision.allocations:
        out.append("Fund nothing: no eligible placement clears every condition at the cutoff.")
    if decision.unallocated > 0:
        shared = case.spec.get("shared_cap")
        spent_shared = sum(usd for p, usd in decision.allocations if shared and p.ad_id in shared["ads"])
        why = "."
        if shared and spent_shared >= shared["usd"] - 0.005:
            why = f" because {' and '.join(shared['ads'])} have reached their shared {money(shared['usd'])} cap."
        elif decision.allocations and family == "greedy":
            why = " because the passing placements are at their caps."
        out.append(f"{money(decision.unallocated)} stays unallocated" + why)
    return out


def _exclusion_sentences(case: Case, decision: Decision) -> list[str]:
    funded = {key(p) for p, _ in decision.allocations}
    rejected = [p for p in case.pairs if key(p) not in funded and key(p) in decision.excluded]
    rejected.sort(key=lambda p: (p.cost_per_outcome is None, p.cost_per_outcome or 0, key(p)))
    out = []
    for pair in rejected[:2]:
        price = f" (historically {money(pair.cost_per_outcome)} each)" if pair.cost_per_outcome else ""
        out.append(f"{_where(pair)}{price} is left out because {decision.excluded[key(pair)]}"
                   + (f" ({_rate(pair)})." if "limit is missed" in decision.excluded[key(pair)] else "."))
    if any(p.secondary_status == "pending" for p in case.pairs) and not case.spec.get("worst_case"):
        out.append("Results still pending at the cutoff are not treated as passes.")
    if any(not p.scope["eligible"] for p in case.all_pairs):
        out.append("History from ineligible audiences does not fund anything.")
    return out


def _funnel_sentence(store: Store, case: Case, decision: Decision) -> str | None:
    pairs = [p for p, _ in decision.allocations] or [p for p in case.pairs if p.outcomes is not None]
    parts = []
    for pair in pairs[:2]:
        totals: dict[str, int] = {}
        for delivery_id in pair.delivery_ids:
            latest: dict[str, dict] = {}
            for row in store.outcomes.get(delivery_id, []):
                if row["stage"] == "funnel" and row["event"] != "outbound_click" and row["count"] is not None \
                        and row["reported_on"] <= case.request["as_of"]:
                    if row["event"] not in latest or row["reported_on"] > latest[row["event"]]["reported_on"]:
                        latest[row["event"]] = row
            for event, row in latest.items():
                totals[event] = totals.get(event, 0) + row["count"]
        for event, total in totals.items():
            parts.append(f"{_where(pair)} logged {total} {event.replace('_', ' ')} but {pair.outcomes} {event_name(case)}")
    if not parts:
        return None
    return ("; ".join(parts) + ". The first figure is an earlier step, so the booking follows the completed outcome.")


def _reference_sentence(store: Store, case: Case) -> str | None:
    delivery = store.deliveries.get(case.spec.get("reference_delivery"))
    if not delivery:
        return None
    request = case.request
    reasons = []
    scope = next((s for s in case.scopes if s["scope_id"] == delivery["scope_id"]), None)
    if scope is None or not scope["eligible"]:
        reasons.append("it ran outside the eligible audiences")
    if delivery["delivery_date"] > request["as_of"]:
        reasons.append("it is dated after the cutoff")
    if not store.outcome(delivery["delivery_id"], request["success_event"], request["as_of"]):
        reasons.append(f"it reports no {event_name(case)} count")
    if not store.secondary_at(delivery["delivery_id"], request["secondary_metric"], request["as_of"]):
        reasons.append(f"it has no {metric_name(case)} result")
    if reasons:
        return f"{delivery['delivery_id']} is not a usable benchmark: " + " and ".join(reasons) + "."
    return f"{delivery['delivery_id']} is shown for reference only; the booking uses the eligible placement results."


def _cta_sentence(store: Store, case: Case, decision: Decision) -> str | None:
    """CTA clicks per 100 playbacks that reached the start of each reported segment."""
    pairs = [p for p, _ in decision.allocations] or case.pairs
    for pair in pairs:
        parts = [f"{s['segment_start_ms'] / 1000:g}s to {s['segment_end_ms'] / 1000:g}s: "
                 f"{num(100 * s['cta_clicks'] / s['playbacks_at_start'])} ({s['cta_clicks']} of {s['playbacks_at_start']})"
                 for d in pair.delivery_ids for s in store.segments.get(d, [])
                 if s["reported_on"] <= case.request["as_of"] and s["cta_clicks"] is not None and s["playbacks_at_start"]]
        if parts:
            return f"CTA clicks per 100 starts for {_where(pair)}: " + "; ".join(parts) + "."
    return None


def rationale(store: Store, case: Case, decision: Decision, gates: dict, comps: list[dict],
              extra: list[str]) -> str:
    spec = case.spec
    sentences = _funding_sentences(case, decision)
    passing = [v for v in gates.values() if v["passes"]]
    if gates:
        funded = [gates[key(p)] for p, _ in decision.allocations if key(p) in gates]
        shown = funded[0] if funded else (passing[0] if passing else next(iter(gates.values())))
        sentences.append(f"Creative check against the signed condition: {shown['evidence'].rstrip('.')}.")
    worst = decision.worst_case
    if worst:
        outcome = "passes" if (worst["worst"] <= float(case.request["secondary_limit_pct"]) + 1e-9) else "fails"
        sentences.append(f"With {worst['unresolved']} checks unresolved the rate is between {num(worst['best'])}% and "
                         f"{num(worst['worst'])}%, so the worst case {outcome} {limit_text(case)}; "
                         f"{worst['tolerated']} more failures can be tolerated.")
    if spec.get("ad_values"):
        sentences.append("Historical net value by product: " + "; ".join(
            f"{_where(p)} {p.outcomes} x {money(unit_value(case, p))} - {money(p.spend)} = "
            f"{money(p.outcomes * unit_value(case, p) - p.spend)}"
            for p in case.pairs if p.outcomes is not None and unit_value(case, p) is not None) + ".")
    sentences += _exclusion_sentences(case, decision)
    if spec.get("shared_cap"):
        cap = spec["shared_cap"]
        sentences.append(f"The shared {money(cap['usd'])} cap effective {cap['effective']} covers "
                         f"{' and '.join(cap['ads'])} together.")
    if spec.get("ad_values"):
        sentences.append("Value uses the signed contribution of "
                         + " and ".join(f"{money(v)} for {a}" for a, v in sorted(spec["ad_values"].items())) + ".")
    if spec.get("explains_funnel"):
        sentences.append(_funnel_sentence(store, case, decision) or "")
    if spec.get("reference_delivery"):
        sentences.append(_reference_sentence(store, case) or "")
    if spec.get("deck_credit"):
        sentences.append("The deck's headline credit is not a settled placement result, so each market is judged on its "
                         "own delivery-level counts and checks.")
    if spec.get("breakdown"):
        regions = sorted({s["region"] for s in case.eligible_scopes})
        sentences.append(f"The breakdown that matters is each approved placement ({', '.join(regions)}) on settled "
                         "delivery results, not pooled totals or unapproved audiences.")
    if spec.get("cta_rate"):
        sentences.append(_cta_sentence(store, case, decision) or "")
    if spec.get("attendance_rate"):
        sentences.append("Attendance rates on reviewed records: " + "; ".join(
            f"{_where(p)} {num(100 - p.rate)}% ({p.denominator - p.numerator} of {p.denominator})"
            for p, _ in decision.allocations if p.rate is not None) + ".")
    sentences += extra
    return " ".join(s for s in sentences if s)


def test_note(case: Case, entry: dict) -> str:
    """Plain-language verdict on whether a proposed test can be bought and read in time."""
    if "estimated_cost_usd" not in entry:
        return "No test price is supplied, so the proposed comparison still needs a quote before booking."
    cost, left = entry["estimated_cost_usd"], entry["available_for_test_usd"]
    if cost > left:
        return f"The test needs {money(cost)} but only {money(left)} remains, a shortfall of {money(cost - left)}."
    text = f"The test costs {money(cost)} of the {money(left)} left after rollout"
    if entry.get("sample_size_per_arm") and entry.get("available_sample_per_arm", 0) < entry["sample_size_per_arm"]:
        return (f"{text}, but only {entry['available_sample_per_arm']} of the {entry['sample_size_per_arm']} required "
                "users per arm are available, so do not book it.")
    deadline = case.spec.get("result_deadline")
    if entry.get("result_date"):
        ready = date.fromisoformat(entry["result_date"])
        text += f" and can settle on {ready:%b} {ready.day}"
        if deadline and entry["result_date"] > deadline:
            return text + ", after the deadline, so do not book it."
    return text + "."
