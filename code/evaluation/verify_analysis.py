"""Independent verification of certificates, sensitivity and intervals. No model calls.

    python code/evaluation/verify_analysis.py [output.csv] [traces] [certificates.jsonl]

Facts come from checks.py's own derivation from the raw records and the decision rules are written again here, so
agreement is not the agent agreeing with itself. The request parser and clearance verdicts are shared inputs.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from itertools import combinations
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CODE), str(CODE / "evaluation")]
import analysis  # noqa: E402
import checks  # noqa: E402
from agent.textrules import contribution, parse_request  # noqa: E402

NUMERIC = ("the scope has a zero spend cap", "the settled qualifying count is zero", "the secondary limit is missed",
           "the qualifying count is", "the secondary result is", "the ad has no remaining room")


def money(value: float) -> float:
    return math.floor(value * 100 + 1e-6) / 100


def ceiling(fact: dict, outcomes: int | None) -> float:
    if fact["note_capacity"] == 0:
        return 0.0
    top = math.inf if fact["note_max"] is None else fact["note_max"]
    if fact["note_capacity"] is not None and outcomes:
        top = min(top, money(fact["note_capacity"] * fact["spend"] / outcomes))
    return top


def passes(request: dict, rate: float | None) -> bool:
    limit = float(request["secondary_limit_pct"])
    return rate is not None and (rate <= limit + 1e-9 if request["secondary_operator"] == "<=" else rate >= limit - 1e-9)


def allocate(request: dict, spec: dict, facts: dict, outside: set, notes: dict, budget: float) -> dict:
    """The greedy and single-booking rules, written again. `outside` holds pairs excluded for non-numeric reasons."""
    family, shared = spec["family"], spec.get("shared_cap")
    usable = {k: f for k, f in facts.items()
              if k not in outside and f["scope_cap"] > 0 and f["outcomes"] and passes(request, f["rate"])
              and f["outcomes"] >= spec.get("min_outcomes", 0) and ceiling(f, f["outcomes"]) > 0}

    def value(ad, scope):
        if family == "full_budget_net":
            found = contribution(notes[(ad, scope)]["reason"]) if (ad, scope) in notes else None
        elif "ad_values" in spec:
            found = spec["ad_values"].get(ad)
        else:
            found = float(request["outcome_value_usd"]) if request["outcome_value_usd"] else None
        return None if found is None else found - float(request["incentive_cost_usd"] or 0)

    if family in ("block", "full_budget_net"):
        options = []
        for k, fact in usable.items():
            note = notes.get(k)
            if not note:
                continue
            price = note["max_spend_usd"]
            projected = math.floor(fact["outcomes"] * price / fact["spend"] + 1e-9)
            score = projected if family == "block" else round(projected * value(*k) - price, 2)
            if price <= budget and price <= fact["scope_cap"] and (family == "block" or score > 0):
                options.append((-score, price, k))
        return {min(options)[2]: float(min(options)[1])} if options else {}

    ranked = []
    for k, fact in usable.items():
        cost = fact["spend"] / fact["outcomes"]
        if request["objective"] == "net_value":
            if value(*k) is None or fact["outcomes"] * value(*k) - fact["spend"] <= 0:
                continue
            order = (-(fact["outcomes"] * value(*k) - fact["spend"]) / fact["spend"],)
        elif request["objective"] == "max_confirmed_outcomes":
            order = (-fact["outcomes"], cost)
        else:
            order = (cost,)
        ranked.append((order, k))
    funded, left, used = {}, budget, {}
    shared_left = shared["usd"] if shared else math.inf
    for _, k in sorted(ranked):
        ad, scope = k
        room = min(left, usable[k]["scope_cap"] - used.get(scope, 0), ceiling(usable[k], usable[k]["outcomes"]),
                   shared_left if shared and ad in shared["ads"] else math.inf)
        room = round(room, 2)
        if room > 0:
            funded[k] = room
            used[scope] = used.get(scope, 0) + room
            left -= room
            if shared and ad in shared["ads"]:
                shared_left -= room
    return funded


def wilson(k: int, n: int) -> tuple[float, float]:
    """The score interval found by solving |p_hat - p| = z * sqrt(p (1 - p) / n) numerically."""
    hat = k / n

    def edge(low: float, high: float) -> float:
        inside = lambda p: abs(hat - p) <= analysis.Z * math.sqrt(p * (1 - p) / n) + 1e-15
        for _ in range(80):
            mid = (low + high) / 2
            if inside(mid) == inside(high):
                high = mid
            else:
                low = mid
        return (low + high) / 2

    return (0.0 if k == 0 else 100 * edge(0.0, hat), 100.0 if k == n else 100 * edge(1.0, hat))


def poisson_exact(count: int) -> tuple[float, float]:
    """Garwood's exact 95% interval for a Poisson mean."""
    def cdf(k, mean):
        return sum(math.exp(i * math.log(mean) - mean - math.lgamma(i + 1)) for i in range(k + 1)) if k >= 0 else 0.0

    def solve(k, target):
        low, high = 1e-9, count + 10 * math.sqrt(count + 1) + 20
        for _ in range(100):
            mid = (low + high) / 2
            low, high = (mid, high) if cdf(k, mid) > target else (low, mid)
        return low

    return (0.0 if count == 0 else solve(count - 1, 0.975)), solve(count, 0.025)


def main() -> int:
    root = CODE.parent
    output, traces, certificates = (sys.argv[1:] + [None] * 3)[:3]
    output = output or root / "output.csv"
    traces = Path(traces or CODE / "traces")
    certificates = certificates or CODE / "evaluation" / "certificates.jsonl"
    csv.field_size_limit(10**8)
    rows = {r["case_id"]: r for r in csv.DictReader(open(output, encoding="utf-8"))}
    db, requests = checks.Records(), {r["case_id"]: r for r in checks.requests()}
    problems: dict[str, list] = {"certificate": [], "sensitivity": [], "uncertainty": []}
    counted = {"certificates": 0, "evidence": 0, "thresholds": 0, "budget_points": 0, "intervals": 0, "poisson": 0}
    worst_gap = [0.0, 0.0]  # Byar against exact: absolute relative error for counts below 5 and from 5 up
    seen_counts: set[int] = set()
    for line in open(certificates, encoding="utf-8"):
        item = json.loads(line)
        case_id, cert, sense = item["case_id"], item["certificate"], item["sensitivity"]
        request, row = requests[case_id], rows[case_id]
        spec = parse_request(request)
        facts = checks.facts(db, request)
        budget = float(request["budget_usd"])
        counted["certificates"] += 1

        def bad(kind, text):
            problems[kind].append(f"{case_id}: {text}")

        stated = {(a["ad_variant_id"], a["scope"]["scope_id"]): float(a["allocation_usd"])
                  for a in json.loads(row["allocations_json"])}
        funded = {(f["ad"], f["scope"]): float(f["usd"]) for f in cert["funded"]}
        if funded != stated:
            bad("certificate", "funded placements differ from the output row")
        if cert["objective"] != request["objective"] or cert["budget_usd"] != budget:
            bad("certificate", "objective or budget differs from the request")
        if abs(cert["unallocated_usd"] - float(row["unallocated_budget_usd"])) > 0.005:
            bad("certificate", "unallocated amount differs")
        for source in cert["evidence"]:
            counted["evidence"] += 1
            if source.startswith(("case_", "scope_")):
                continue
            exists, visible = checks._dated(db, source, case_id)
            if not exists and source not in db.ads and not source.startswith(("brief", "comparison")):
                bad("certificate", f"evidence {source} does not exist")
            elif visible and visible > request["as_of"]:
                bad("certificate", f"evidence {source} is after the cutoff")
        spent = sum(funded.values())
        if ("budget" in cert["binding_constraints"]) != (abs(spent - budget) < 0.005):
            bad("certificate", "budget binding flag is wrong")
        for scope in {s for _, s in funded}:
            cap = next(f["scope_cap"] for k, f in facts.items() if k[1] == scope)
            full = abs(sum(u for k, u in funded.items() if k[1] == scope) - cap) < 0.005
            if (f"scope cap: {scope}" in cert["binding_constraints"]) != full:
                bad("certificate", f"scope cap flag for {scope} is wrong")
        for entry in cert["not_funded"]:
            fact, why = facts[(entry["ad"], entry["scope"])], entry["why"]
            truth = {"the scope has a zero spend cap": fact["scope_cap"] == 0,
                     "the settled qualifying count is zero": fact["outcomes"] == 0,
                     "the secondary limit is missed": not passes(request, fact["rate"]),
                     "the qualifying count is": fact["primary_status"] != "confirmed",
                     "the secondary result is": fact["secondary_status"] != "confirmed",
                     "the ad has no remaining room": ceiling(fact, fact["outcomes"]) == 0}
            for prefix, holds in truth.items():
                # A projected worst case replaces a pending result, so its failure is checked by checks.py instead.
                if why.startswith(prefix) and not holds and not spec.get("worst_case"):
                    bad("certificate", f"stated reason '{why}' is not true for {entry['ad']}")

        if spec["family"] == "bundle":
            if sense["outcome_drop_pct_that_switches"]:
                bad("sensitivity", "a bundle reports an outcome threshold")
            continue
        outside = {(e["ad"], e["scope"]) for e in cert["not_funded"]
                   if not e["why"].startswith(NUMERIC) and "no room" not in e["why"]
                   and "only one can be bought" not in e["why"]}
        if spec.get("worst_case"):
            continue  # projected checks are re-derived by verify_discrete and checks.py
        trace = json.loads((traces / f"{case_id}.json").read_text(encoding="utf-8"))
        notes = {}
        case = analysis.build_case(STORE, request)
        for pair in case.pairs:
            note = pair.quote if spec["family"] == "block" else pair.finance
            if note:
                notes[(pair.ad_id, pair.scope_id)] = note
        mine = allocate(request, spec, facts, outside, notes, budget)
        if set(mine) != set(funded) or any(abs(mine[k] - funded[k]) > 0.02 for k in mine):
            bad("sensitivity", f"independent rule funds {sorted(mine)} not {sorted(funded)}")
            continue
        for label, same in sense["same_placements_at_budget"].items():
            counted["budget_points"] += 1
            factor = float(label[:-1])
            again = allocate(request, spec, facts, outside, notes, round(budget * factor, 2))
            if (set(again) == set(funded)) != same:
                bad("sensitivity", f"budget {label} disagrees")
        for name, stated_drop in sense["outcome_drop_pct_that_switches"].items():
            counted["thresholds"] += 1
            k = tuple(name.split("|"))
            found = None
            for percent in range(1, 91):
                changed = {**facts, k: {**facts[k], "outcomes": math.floor(facts[k]["outcomes"] * (1 - percent / 100))}}
                if set(allocate(request, spec, changed, outside, notes, budget)) != set(funded):
                    found = percent
                    break
            if found != stated_drop:
                bad("sensitivity", f"threshold for {name}: independent {found}, certificate {stated_drop}")

        for name, unsure in item["uncertainty"].items():
            fact = facts[tuple(name.split("|"))]
            if "secondary_pct_95" in unsure:
                counted["intervals"] += 1
                pair = next(p for p in case.pairs if f"{p.ad_id}|{p.scope_id}" == name)
                expected = wilson(pair.numerator, pair.denominator)
                if any(abs(a - b) > 0.02 for a, b in zip(expected, unsure["secondary_pct_95"])):
                    bad("uncertainty", f"secondary interval for {name}: {unsure['secondary_pct_95']} vs {expected}")
                if fact["rate"] is not None and not (expected[0] - 1e-6 <= fact["rate"] <= expected[1] + 1e-6):
                    bad("uncertainty", f"observed rate outside its interval for {name}")
            if "cost_per_outcome_95" in unsure:
                counted["poisson"] += 1
                count = fact["outcomes"]
                seen_counts.add(count)
                if unsure["cost_per_outcome_95"][1] is None and count:
                    bad("uncertainty", f"missing upper cost bound for {name}")
    for count in sorted(seen_counts | set(range(0, 31))):
        exact = poisson_exact(count)
        low, high = analysis.cost_interval(1.0, count)
        mine = (0.0 if high is None else 1 / high, 1 / low)  # cost bounds back to count bounds
        gaps = [abs(a - b) / b for a, b in zip(mine, exact) if b]
        slot = 0 if count < 5 else 1
        worst_gap[slot] = max(worst_gap[slot], *gaps)
    if len(sys.argv) == 1:
        (CODE / "evaluation" / "results").mkdir(exist_ok=True)
        (CODE / "evaluation" / "results" / "verification.json").write_text(json.dumps(
            {"checked": counted, "problems": problems,
             "byar_vs_exact_worst_pct": {"counts_0_4": round(100 * worst_gap[0], 1),
                                         "counts_5_up": round(100 * worst_gap[1], 1)}}, indent=1),
            encoding="utf-8", newline="\n")
    print("checked", counted)
    print(f"Byar approximation against the exact Poisson interval, worst relative error: counts 0-4 "
          f"{100 * worst_gap[0]:.1f}%, counts 5 and up {100 * worst_gap[1]:.1f}%")
    for kind, found in problems.items():
        print(f"{kind}: {len(found)} problems", *found[:8], sep="\n  ")
    return 1 if any(problems.values()) else 0


from agent.data import Store  # noqa: E402

STORE = Store()

if __name__ == "__main__":
    raise SystemExit(main())
