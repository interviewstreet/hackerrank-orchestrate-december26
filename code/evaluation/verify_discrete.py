"""Independent check of the allocation families that are not linear programmes.

Options and limits are rebuilt from evaluation/checks.py facts and the raw account notes; the solver is not called.
Exclusive bookings and bundles are enumerated. For the confirmed-outcomes ranking it checks that the stated priority
was followed, which is a conformance check rather than an optimality proof.

    python code/evaluation/verify_discrete.py [output.csv] [traces dir]
"""
from __future__ import annotations

import collections
import csv
import json
import math
import re
import sys
from itertools import combinations
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CODE))
sys.path.insert(0, str(CODE / "evaluation"))

import checks  # noqa: E402
from agent.textrules import parse_request  # noqa: E402

EPS = 0.011


def eligible(request, facts, blocked) -> dict:
    found = re.search(r"Require at least (\d+) confirmed outcomes", request["question"])
    minimum = int(found.group(1)) if found else 1
    return {k: f for k, f in facts.items() if k not in blocked and f["primary_status"] == "confirmed"
            and f["outcomes"] >= max(minimum, 1) and f["rate"] is not None and checks._passes(request, f["rate"])}


def booking(db, request, facts, spec, blocked) -> list[tuple]:
    """(score, price, key) for every signed exclusive booking that is affordable."""
    full = spec["family"] == "full_budget_net"
    options = []
    for key, f in eligible(request, facts, blocked).items():
        notes = [n for n in db.notes_of[key] if n["reported_on"] <= request["as_of"]
                 and n["effective_on"] <= request["as_of"] and n["reason"].startswith("Signed")
                 and (n["reason"].startswith("Signed account finance terms") if full
                      else "booking" in n["reason"] and "indivisible" in n["reason"])]
        if not notes:
            continue
        note = max(notes, key=lambda n: (n["effective_on"], n["limit_id"]))
        price = note["max_spend_usd"]
        if price > float(request["budget_usd"]) + EPS or price > f["scope_cap"] + EPS:
            continue
        score = math.floor(f["outcomes"] * price / f["spend"] + 1e-9)
        if full:
            money = re.search(r"\$(\d+(?:\.\d+)?)", note["reason"])
            unit = spec.get("ad_values", {}).get(key[0])
            if unit is None:
                from agent.textrules import contribution
                unit = contribution(note["reason"])
            if unit is None or money is None:
                continue
            score = score * (unit - float(request["incentive_cost_usd"] or 0)) - price
            if score <= 0:
                continue
        options.append((score, price, key))
    return options


def bundle_best(request, spec) -> tuple[int, float]:
    """Most orders (then least spend) over every non-overlapping set of the quoted options."""
    limit, cap = float(request["secondary_limit_pct"]), spec.get("per_market_cap")
    best = (0, 0.0)
    for size in range(1, len(spec["bundle"]) + 1):
        for chosen in combinations(spec["bundle"], size):
            legs = [g for o in chosen for g in o["legs"]]
            if len({(g["ad"], g["market"]) for g in legs}) != len(legs):
                continue
            spend, installs = sum(g["usd"] for g in legs), sum(g["installs"] for g in legs)
            if spend > float(request["budget_usd"]) or 100 * sum(g["uninstalls"] for g in legs) / installs > limit:
                continue
            if cap and any(100 * sum(g["uninstalls"] for g in legs if g["market"] == m)
                           / sum(g["installs"] for g in legs if g["market"] == m) > cap
                           for m in {g["market"] for g in legs}):
                continue
            orders = sum(g["orders"] for g in legs)
            if (orders, -spend) > (best[0], -best[1]):
                best = (orders, spend)
    return best


def check(db, request, row, blocked) -> tuple[str, str | None]:
    """Return (method, problem). method is None-like "linear" for cases the LP check covers."""
    spec = parse_request(request)
    family = spec["family"]
    facts = checks.facts(db, request)
    got = {(a["ad_variant_id"], a["scope"]["scope_id"]): float(a["allocation_usd"])
           for a in json.loads(row["allocations_json"])}
    if family in ("block", "full_budget_net"):
        options = booking(db, request, facts, spec, blocked)
        if not options:
            return "enumeration", "funded although no booking qualifies" if got else None
        top = max(o[0] for o in options)
        cheapest = min(o[1] for o in options if o[0] >= top - EPS)
        right = len(got) == 1 and any(k in got and s >= top - EPS and abs(p - cheapest) < EPS for s, p, k in options)
        return "enumeration", None if right else f"best booking scores {top:g} at ${cheapest:g}; chose {got}"
    if family == "bundle":
        orders, spend = bundle_best(request, spec)
        chosen = [g for o in spec["bundle"] for g in o["legs"]
                  if any(k[0] == g["ad"] and abs(u - g["usd"]) < EPS for k, u in got.items())]
        right = (sum(g["orders"] for g in chosen), sum(got.values())) == (orders, spend)
        return "enumeration", None if right else f"best is {orders} orders for ${spend:g}; chose {got}"
    if request["objective"] != "max_confirmed_outcomes":
        return "linear", None
    pool = eligible(request, facts, blocked)
    shared = spec.get("shared_cap")
    for key, usd in got.items():
        if key not in pool:
            return "priority", f"funded ineligible {key}"
        for other, f in pool.items():
            if f["outcomes"] <= pool[key]["outcomes"] or other == key:
                continue
            room = min(f["ceiling"], f["scope_cap"] - sum(u for k, u in got.items() if k[1] == other[1]))
            if shared and other[0] in shared["ads"]:
                room = min(room, shared["usd"] - sum(u for k, u in got.items() if k[0] in shared["ads"]))
            if room - got.get(other, 0) > 0.02 and usd > 0.02:
                return "priority", f"{other} has more confirmed outcomes and unused room but {key} was funded"
    return "priority", None


def main() -> None:
    output = sys.argv[1] if len(sys.argv) > 1 else str(checks.ROOT / "output.csv")
    traces = Path(sys.argv[2] if len(sys.argv) > 2 else checks.ROOT / "code" / "traces")
    db = checks.Records()
    rows = {r["case_id"]: r for r in csv.DictReader(open(output, encoding="utf-8", newline=""))}
    tally, problems = collections.Counter(), []
    for request in checks.requests():
        trace = json.loads((traces / f"{request['case_id']}.json").read_text(encoding="utf-8"))
        gate = next((s for s in trace["steps"] if s["step"] == "creative_gate"), {"verdicts": {}})
        blocked = {tuple(k.split("|")) for k, v in gate["verdicts"].items() if not v["passes"]}
        method, problem = check(db, request, rows[request["case_id"]], blocked)
        tally[method] += 1
        if problem:
            problems.append((request["case_id"], method, problem))
    print(dict(tally), f"problems {len(problems)}")
    for p in problems[:15]:
        print(*p)


if __name__ == "__main__":
    main()
