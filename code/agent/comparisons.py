"""Completed A/B readouts and proposed test designs, computed from the records."""
from __future__ import annotations

import math
import re
from datetime import date, timedelta

from . import textrules
from .data import Case, Pair, Store

_WORDS = {"one": 1, "two": 2, "three": 3}


def _arm(store: Store, case: Case, rows: list[dict]) -> dict:
    request, as_of = case.request, case.request["as_of"]
    arm = {"arm": rows[0]["arm_id"], "deliveries": [], "spend": 0.0, "outcomes": 0, "num": 0, "den": 0,
           "reports": [], "windows": set(), "scopes": set()}
    for row in rows:
        delivery = store.deliveries[row["delivery_id"]]
        arm["ad"] = delivery["ad_id"]
        arm["deliveries"].append(delivery["delivery_id"])
        arm["scopes"].add(delivery["scope_id"])
        arm["spend"] += delivery["spend_usd"]
        outcome = store.outcome(delivery["delivery_id"], request["success_event"], as_of)
        check = store.secondary_at(delivery["delivery_id"], request["secondary_metric"], as_of)
        for report in (outcome, check):
            if report:
                arm["reports"].append(report["report_id"])
        if outcome is None or outcome["count"] is None or arm["outcomes"] is None:
            arm["outcomes"] = None
        else:
            arm["outcomes"] += outcome["count"]
        if check is None or check["numerator"] is None or arm["num"] is None:
            arm["num"] = None
        else:
            arm["num"] += check["numerator"]
            arm["den"] += check["denominator"]
        window = store.served_window(delivery["delivery_id"], as_of)
        if window:
            arm["windows"].add(window)
    return arm


def _changes(store: Store, control: dict, treatment: dict, elements: str) -> list[str]:
    a, b = store.ads[control["ad"]], store.ads[treatment["ad"]]
    changes = []
    old, new = (a["ad_copy"] or "").strip(), (b["ad_copy"] or "").strip()
    if old != new:
        if old and new.endswith(old):
            changes.append(f"added opening line “{new[:-len(old)].strip()}”")
        elif bool(re.search("[^\x00-\x7f‘’“”…—–]", old)) != bool(re.search("[^\x00-\x7f‘’“”…—–]", new)):
            changes.append("copy language (translation)")
        else:
            changes.append("caption wording")
    if (a["cta"] or "") != (b["cta"] or ""):
        changes.append(f"CTA label ({a['cta'] or 'none'} to {b['cta'] or 'none'})")
    if a["media_path"] != b["media_path"]:
        if "text only" in elements:
            changes.append("video attached versus text only")
        elif "cup composition" in elements:
            changes += ["cup composition", "featured flavor"]
        else:
            changes.append("media asset")
    elif control["windows"] != treatment["windows"]:
        changes.append("portion of the video that played")
    return changes


def _describe(arm: dict, request: dict) -> str:
    label = f"{arm['arm']} ({arm['ad']}, {' and '.join(arm['deliveries'])})"
    if arm["outcomes"] is None:
        primary = "qualifying count pending"
    elif arm["outcomes"] == 0:
        primary = f"0 qualifying outcomes on ${arm['spend']:.2f}"
    else:
        primary = (f"{arm['outcomes']} qualifying outcomes on ${arm['spend']:.2f} "
                   f"(${arm['spend'] / arm['outcomes']:.2f} each)")
    if arm["num"] is None or not arm["den"]:
        secondary = "secondary result pending"
    else:
        rate = 100 * arm["num"] / arm["den"]
        limit = float(request["secondary_limit_pct"])
        ok = rate <= limit + 1e-9 if request["secondary_operator"] == "<=" else rate >= limit - 1e-9
        secondary = (f"{arm['num']}/{arm['den']} = {rate:.2f}% on {request['secondary_metric']}, "
                     f"{'meets' if ok else 'misses'} {request['secondary_operator']}{limit:g}%")
    return f"{label}: {primary}; {secondary}."


def analyze(store: Store, case: Case) -> list[dict]:
    """Completed comparisons that used this request's deliveries and were reported by the cutoff."""
    mine = {d for p in case.all_pairs for d in p.delivery_ids}
    ids = sorted({r["comparison_id"] for d in mine for r in store.test_of.get(d, [])
                  if r["reported_on"] <= case.request["as_of"]})
    results = []
    for comparison_id in ids:
        rows = store.tests[comparison_id]
        arms = [_arm(store, case, [r for r in rows if r["arm_id"] == a]) for a in sorted({r["arm_id"] for r in rows})]
        control, treatment = arms[0], arms[-1]
        elements = " ".join(r["changed_element"] for r in rows)
        changes = _changes(store, control, treatment, elements)
        problem = next((p for r in rows if (p := textrules.assignment_problem(r["assignment_method"]))), None)
        equal_spend = abs(control["spend"] - treatment["spend"]) < 0.01
        held = [name for name, word in (("caption", "caption"), ("CTA label", "CTA"), ("media", "media"))
                if not any(word.lower() in c.lower() or (word == "caption" and "opening line" in c) for c in changes)]
        held += ["audience", "placement", "offer"] + (["spend per arm"] if equal_spend else [])
        finding = " ".join(_describe(a, case.request) for a in arms)
        if problem:
            finding += f" The assignment is not sound ({problem}), so the difference cannot be credited to the edit."
        elif len(changes) > 1:
            finding += (" More than one thing changed (" + "; ".join(changes) +
                        "), so this compares the two ads as shipped and credits no single element.")
        elif changes:
            finding += f" Only one element differed ({changes[0]}), so the difference applies to that change for this audience."
        results.append({"status": "analyzed", "comparison_id": comparison_id, "arms": [a["arm"] for a in arms],
                        "varied": changes or ["not identified in the records"], "held_fixed": held,
                        "finding": finding, "_arms": arms, "_problem": problem,
                        "_isolates": not problem and len(changes) == 1})
    return results


def _offer_options(case: Case, pair: Pair) -> list[dict]:
    """Signed test slots quoted in the account notes that are visible at the cutoff."""
    notes = [n for n in pair.offers if not n["reason"].startswith("Provisional")]
    if not notes:
        return []
    note = notes[-1]
    text, year = note["reason"], case.request["as_of"][:4]

    def start_date(pattern: str) -> date | None:
        found = re.search(pattern, text)
        return date(int(year), textrules.MONTHS[found.group(1)], int(found.group(2))) if found else None

    def slot(name, cost, need, available, per_day, start, review):
        review_days = _WORDS.get(review) or int(review)
        ready = start + timedelta(days=math.ceil(int(need) / int(per_day)) + review_days)
        return {"name": name, "cost": float(cost), "need": int(need), "available": int(available),
                "result_date": ready.isoformat(), "note": note["limit_id"]}

    options = []
    ikea = re.search(r"\$(\d+) for each arm and the experiment readout setup is \$(\d+) once\. Each arm must book "
                     r"(\d+) distinct eligible recipients, with (\d+) available per arm in total and (\d+) assigned "
                     r"per arm per day\. Allow (\w+) days", text)
    if ikea:
        per_arm, setup, need, available, per_day, review = ikea.groups()
        start = start_date(r"test slot is (\w+) (\d+)")
        if start:
            options.append(slot("signed slot", 2 * int(per_arm) + int(setup), need, available, per_day, start, review))
    plain = re.search(r"Media is \$(\d+) per arm with no setup charge\. The slot takes (\d+) unique eligible people "
                      r"per arm, with (\d+) available per arm and room to assign (\d+) per arm each day\. "
                      r"Allow (\w+) days", text)
    begins = re.search(r"begins (\d{4}-\d\d-\d\d)", text)
    if plain and begins:
        per_arm, need, available, per_day, review = plain.groups()
        options.append(slot("signed slot", 2 * int(per_arm), need, available, per_day,
                            date.fromisoformat(begins.group(1)), review))
    start = start_date(r"Start (\w+) (\d+)")
    review = re.search(r"allow (\w+) more days", text)
    if start and review:
        std = re.search(r"Standard costs \$(\d+) total, needs (\d+) assigned users per arm, has (\d+) available per "
                        r"arm in total, and delivers (\d+) per arm per day", text)
        fast = re.search(r"Accelerated costs \$(\d+) total, needs (\d+) per arm, can deliver (\d+) per arm per day, "
                         r"and has (\d+) approved unique users", text)
        if std:
            options.append(slot("Standard", *std.groups(), start, review.group(1)))
        if fast:
            cost, need, per_day, available = fast.groups()
            options.append(slot("Accelerated", cost, need, available, per_day, start, review.group(1)))
    return options


def propose(case: Case, decision, lead: Pair, change: str, varied: str) -> dict:
    """A future test on the lead ad. Cost, sample and timing come from the request or signed notes."""
    request, spec = case.request, case.spec
    change = re.sub(r"^(?:the ad|an ad|ad) with ", "", change.strip().rstrip("."))
    metric = {"cost_per_outcome": "lowers cost per qualifying outcome",
              "net_value": "raises net contribution per advertising dollar",
              "max_confirmed_outcomes": "raises qualifying outcomes at equal spend"}[request["objective"]]
    limit = f"{request['secondary_metric']} {request['secondary_operator']} {float(request['secondary_limit_pct']):g}%"
    entry = {
        "status": "proposed", "comparison_id": None,
        "arms": [f"A: {lead.ad_id} as currently delivered", f"B: {lead.ad_id} with {change}"],
        "varied": [varied],
        "held_fixed": [f"audience: {lead.scope['audience']}", f"placement: {lead.scope['channel']} in {lead.scope['region']}",
                       "offer", "CTA label", "destination", "every other creative element", "dates", "spend per arm"],
        "decision_rule": f"Split the eligible audience at random. After both arms settle, switch to B only if it {metric} "
                         f"and {limit} is met. Keep A if the result is missing or unclear.",
    }
    if re.search(r"\bCTA\b|button", varied, re.I):
        entry["held_fixed"].remove("CTA label")
    available = decision.unallocated
    deadline = spec.get("result_deadline")
    offers = _offer_options(case, lead)
    if offers:
        for option in offers:
            option["fits"] = (option["cost"] <= available and option["available"] >= option["need"]
                              and (not deadline or option["result_date"] <= deadline))
        feasible = [o for o in offers if o["fits"]]
        pick = max(feasible, key=lambda o: o["need"]) if feasible else min(offers, key=lambda o: o["cost"])
        entry.update({"estimated_cost_usd": pick["cost"], "available_for_test_usd": available,
                      "fits_budget": pick["cost"] <= available, "sample_size_per_arm": pick["need"],
                      "available_sample_per_arm": pick["available"], "result_date": pick["result_date"]})
        if deadline:
            entry["fits_deadline"] = pick["result_date"] <= deadline
        entry["slot_checks"] = [
            f"{o['name']}: ${o['cost']:g}, needs {o['need']} of {o['available']} per arm, result {o['result_date']}, "
            f"{'feasible' if o['fits'] else 'not feasible'}" for o in offers]
        entry["_offer_note"] = pick["note"]
    elif spec.get("test_floor"):
        cost = 2 * spec["test_floor"]["per_arm"] + spec["test_floor"]["setup"]
        entry.update({"estimated_cost_usd": cost, "available_for_test_usd": available, "fits_budget": cost <= available})
    return entry


def rerun(case: Case, decision, comp: dict, crop: int | None) -> dict:
    """A clean repeat of a comparison whose assignment could not be trusted."""
    control, treatment = comp["_arms"][0], comp["_arms"][-1]
    render = f" in its cleared top-{crop}% render" if crop else ""
    limit = f"{case.request['secondary_metric']} {case.request['secondary_operator']} " \
            f"{float(case.request['secondary_limit_pct']):g}%"
    return {"status": "proposed", "comparison_id": None,
            "arms": [f"A: {control['ad']}{render}", f"B: {treatment['ad']}{render}"],
            "varied": list(comp["varied"]), "held_fixed": list(comp["held_fixed"]) + ["dates"],
            "decision_rule": "Assign each eligible person once from a single locked roster with a shared identity key, "
                             f"with no refills or overlap. Switch to B only if it does better than A after both arms "
                             f"settle and {limit} is met."}


def apply_verdict(case: Case, comp: dict, regions: set[str]) -> str:
    """Can the edit tested in this comparison be rolled out in the placement the client names?"""
    control, treatment = comp["_arms"][0], comp["_arms"][-1]
    if comp["_problem"]:
        return "Do not apply the edit on this evidence, because the assignment was not sound."
    if not comp["_isolates"]:
        return "Do not credit any single edit from this test, because more than one element changed."
    asked = [r for r in regions if re.search(rf"\bin {re.escape(r)}\b", case.request["question"])]
    tested = {s["region"] for s in case.scopes if s["scope_id"] in treatment["scopes"]}
    if asked and not set(asked) & tested:
        return f"The test did not run in {asked[0]}, so the edit needs its own check there before it is applied."
    if not treatment["outcomes"] or not control["outcomes"] or not treatment["den"]:
        return "Wait: the results needed to judge the edit are not settled."
    rate = 100 * treatment["num"] / treatment["den"]
    limit = float(case.request["secondary_limit_pct"])
    passes = rate <= limit + 1e-9 if case.request["secondary_operator"] == "<=" else rate >= limit - 1e-9
    better = treatment["spend"] / treatment["outcomes"] < control["spend"] / control["outcomes"]
    if passes and better:
        return (f"The edit in {treatment['ad']} can be applied for the tested audience and placement: it cost less per "
                "outcome than the control and met the limit.")
    reason = "it missed the limit" if not passes else "it did not cost less per outcome than the control"
    return f"Do not apply the edit: {reason}."
