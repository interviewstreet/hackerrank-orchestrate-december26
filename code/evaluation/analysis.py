"""Decision certificates, sensitivity and uncertainty for each allocation. No model calls.

The run writes these itself (code/main.py); this command rebuilds them.

    python code/evaluation/analysis.py --output output.csv --traces code/traces --report-dir code/evaluation

Reads the finished run; it never changes an allocation.
"""
from __future__ import annotations

import argparse
import collections
import copy
import csv
import json
import math
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
from agent import solvers  # noqa: E402
from agent.data import Store, build_case, meets, read_requests  # noqa: E402

Z = 1.96
BUDGET_FACTORS = (0.75, 0.9, 1.1, 1.25)
MIN_OUTCOMES, MIN_COHORT = 5, 30  # below these an interval is too wide to lean on; flagged, never hidden


def gates_of(trace: dict) -> dict:
    """The clearance verdicts the run used, so re-solving starts from the same facts."""
    for step in trace["steps"]:
        if step["step"] == "creative_gate":
            return {tuple(k.split("|")): v for k, v in step["verdicts"].items()}
    return {}


def funded(decision) -> dict:
    return {solvers.key(p): usd for p, usd in decision.allocations}


def wilson(k: int, n: int) -> tuple[float, float]:
    """95% Wilson score interval for a proportion, in percent."""
    p, z2 = k / n, Z * Z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return 100 * max(0.0, centre - half), 100 * min(1.0, centre + half)


# Exact (Garwood) 95% bounds for counts too small for the approximation below.
_EXACT = ((0.0, 3.6889), (0.02532, 5.5716), (0.24221, 7.2247), (0.61867, 8.7673), (1.08987, 10.2416))


def cost_interval(spend: float, count: int) -> tuple[float, float | None]:
    """95% interval for cost per outcome, treating the count as Poisson: exact below 5, Byar's approximation above."""
    if count < len(_EXACT):
        low, high = _EXACT[count]
    else:
        low = count * (1 - 1 / (9 * count) - Z / (3 * math.sqrt(count))) ** 3
        high = (count + 1) * (1 - 1 / (9 * (count + 1)) + Z / (3 * math.sqrt(count + 1))) ** 3
    return spend / high, (spend / low if low > 0 else None)


def uncertainty(case, pair) -> dict:
    limit, operator = float(case.request["secondary_limit_pct"]), case.request["secondary_operator"]
    found: dict = {"outcomes": pair.outcomes, "secondary_cohort": pair.denominator}
    weak = []
    if pair.outcomes is None:
        weak.append("outcome count not settled")
    elif pair.outcomes < MIN_OUTCOMES:
        weak.append(f"fewer than {MIN_OUTCOMES} outcomes")
    if not pair.denominator:
        weak.append("no secondary result")
    elif pair.denominator < MIN_COHORT:
        weak.append(f"secondary cohort below {MIN_COHORT}")
    if weak:
        found["insufficient_evidence"] = weak
    if pair.outcomes is not None:
        low, high = cost_interval(pair.spend, pair.outcomes)
        found["cost_per_outcome_95"] = [round(low, 2), None if high is None else round(high, 2)]
    if pair.numerator is not None and pair.denominator:
        low, high = wilson(pair.numerator, pair.denominator)
        found["secondary_pct_95"] = [round(low, 2), round(high, 2)]
        found["limit_reading"] = ("interval straddles the limit" if low <= limit <= high else
                                  "interval wholly passes" if meets((low + high) / 2, operator, limit) else
                                  "interval wholly fails")
    return found


def binding(case, decision) -> list[str]:
    found, budget = [], float(case.request["budget_usd"])
    spent = sum(usd for _, usd in decision.allocations)
    if abs(spent - budget) < 0.005:
        found.append("budget")
    by_scope: dict = {}
    for pair, usd in decision.allocations:
        by_scope[pair.scope_id] = by_scope.get(pair.scope_id, 0) + usd
        if abs(usd - solvers._capacity_cap(pair)) < 0.005:
            found.append(f"ad cap or capacity: {pair.ad_id} in {pair.scope_id}")
    for pair, _ in decision.allocations:
        cap = pair.scope["max_spend_usd"]
        if cap is not None and abs(by_scope[pair.scope_id] - cap) < 0.005:
            found.append(f"scope cap: {pair.scope_id}")
    shared = case.spec.get("shared_cap")
    if shared and abs(sum(u for p, u in decision.allocations if p.ad_id in shared["ads"]) - shared["usd"]) < 0.005:
        found.append("shared ad cap")
    return sorted(set(found))


def with_budget(case, factor: float):
    changed = copy.copy(case)
    changed.request = {**case.request, "budget_usd": str(round(float(case.request["budget_usd"]) * factor, 2))}
    return changed


def why_unfunded(family: str) -> str:
    return {"bundle": "not part of the offered bundle chosen",
            "block": "another quoted booking ranked higher; only one can be bought",
            "full_budget_net": "another quoted booking had a higher projected net value; only one can be bought"}.get(
        family, "ranked below the funded placements; no room left under the budget or caps")


def switching_drop(store, case, gates, base: dict, pair_key) -> int | None:
    """Smallest whole-percent fall in this pair's outcome count that changes which placements are funded."""
    for percent in range(1, 91):
        changed = copy.copy(case)
        changed.pairs = [copy.copy(p) for p in case.pairs]
        for pair in changed.pairs:
            if solvers.key(pair) == pair_key:
                pair.outcomes = math.floor(pair.outcomes * (1 - percent / 100))
        if set(funded(solvers.solve(store, changed, gates))) != set(base):
            return percent
    return None


def analyse(store: Store, request: dict, trace: dict, evidence: list) -> dict:
    if trace.get("abstained"):  # nothing was allocated, so there is nothing to certify or perturb
        status = next(s["status"] for s in trace["steps"] if s["step"] == "constraint_integrity")
        return {"case_id": request["case_id"],
                "certificate": {"objective": request["objective"], "rule_family": None, "funded": [],
                                "not_funded": [], "unallocated_usd": float(trace["output"]["unallocated_budget_usd"]),
                                "binding_constraints": [f"manual review: {status}"],
                                "optimality": "not claimed: no optimization was run"},
                "sensitivity": {"same_placements_at_budget": {f"{f:g}x": True for f in BUDGET_FACTORS},
                                "outcome_drop_pct_that_switches": {}, "outcome_drop_note": "no allocation"},
                "uncertainty": {}}
    case, gates = build_case(store, request), gates_of(trace)
    decision = solvers.solve(store, copy.deepcopy(case), gates)
    base = funded(decision)
    family = case.spec["family"]
    stable = {f"{f:g}x": set(funded(solvers.solve(store, with_budget(copy.deepcopy(case), f), gates))) == set(base)
              for f in BUDGET_FACTORS}
    return {
        "case_id": request["case_id"],
        "certificate": {
            "objective": request["objective"], "rule_family": family, "budget_usd": float(request["budget_usd"]),
            "funded": [{"ad": a, "scope": s, "usd": usd} for (a, s), usd in base.items()],
            "unallocated_usd": decision.unallocated,
            "binding_constraints": binding(case, decision),
            "not_funded": [{"ad": p.ad_id, "scope": p.scope_id,
                            "why": decision.excluded.get(solvers.key(p), why_unfunded(family))}
                           for p in case.pairs if solvers.key(p) not in base],
            "evidence": [e["source_id"] for e in evidence],
            "creative_route": next(({"routing": s.get("routing"), "selection": s.get("selection")}
                                    for s in trace["steps"] if s["step"] == "creative_advice"), None),
            "optimality": {"greedy": "ranked fill; verified separately by the evaluator",
                           "bundle": "exhaustive over the offered bundles"}.get(
                               family, "greedy" if family not in ("block", "full_budget_net")
                               else "best single quoted booking"),
            "assumptions": ["historical cost per outcome holds for the next dollar",
                            "outcome and secondary reports dated after as_of are unknown"],
        },
        "sensitivity": {
            "same_placements_at_budget": stable,
            "outcome_drop_pct_that_switches": {
                f"{p.ad_id}|{p.scope_id}": switching_drop(store, case, gates, base, solvers.key(p))
                for p in case.pairs if solvers.key(p) in base and family != "bundle"},
            "outcome_drop_note": ("not applicable: bundle figures come from the request, not from delivery history"
                                  if family == "bundle" else "whole-percent falls from 1 to 90 in one pair's count"),
        },
        "uncertainty": {f"{p.ad_id}|{p.scope_id}": uncertainty(case, p) for p in case.pairs},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", default=str(CODE.parent / "output.csv"))
    parser.add_argument("--traces", default=str(CODE / "traces"))
    parser.add_argument("--report-dir", default=str(CODE / "evaluation"))
    args = parser.parse_args()
    write(args.output, args.traces, args.report_dir)


def write(output, traces, report_dir) -> None:
    """Certificates and the summary, computed from the finished rows and their traces."""
    csv.field_size_limit(10**8)
    claims: collections.Counter = collections.Counter()
    store, requests = Store(), {r["case_id"]: r for r in read_requests()}
    results, mismatched = [], []
    for row in csv.DictReader(open(output, encoding="utf-8")):
        case_id = row["case_id"]
        trace = json.loads((Path(traces) / f"{case_id}.json").read_text(encoding="utf-8"))
        result = analyse(store, requests[case_id], trace, json.loads(row["evidence_refs_json"]))
        results.append(result)
        claims.update((c["kind"], c["status"]) for s in trace["steps"] if s["step"] == "claim_provenance"
                      for c in s["claims"])
        stated = {(a["ad_variant_id"], a["scope"]["scope_id"]): float(a["allocation_usd"])
                  for a in json.loads(row["allocations_json"])}
        if stated != {(f["ad"], f["scope"]): float(f["usd"]) for f in result["certificate"]["funded"]}:
            mismatched.append(case_id)
    out = Path(report_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "certificates.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results),
                                            encoding="utf-8", newline="\n")
    n = len(results)
    held = {f"{f:g}x": sum(r["sensitivity"]["same_placements_at_budget"][f"{f:g}x"] for r in results)
            for f in BUDGET_FACTORS}
    drops = [d for r in results for d in r["sensitivity"]["outcome_drop_pct_that_switches"].values()]
    readings = [u["limit_reading"] for r in results
                for k, u in r["uncertainty"].items() if "limit_reading" in u
                and any(k == f"{f['ad']}|{f['scope']}" for f in r["certificate"]["funded"])]
    lines = ["# Decision analysis", "",
             f"{n} cases; per-case certificates are in `certificates.jsonl`.",
             f"Re-solved allocations that differ from the output: {len(mismatched)} {mismatched[:10]}", "",
             "## Sensitivity", "",
             "| budget | cases funding the same placements |", "| --- | --- |",
             *[f"| {k} | {v} of {n} |" for k, v in held.items()], "",
             f"Funded placements: {len(drops)}. A fall of at most 10% in the outcome count changes the choice for "
             f"{sum(d is not None and d <= 10 for d in drops)}; no fall up to 90% changes it for "
             f"{sum(d is None for d in drops)}.", "",
             "## Uncertainty", "",
             "95% intervals: Wilson for the secondary rate, Poisson (exact below 5 outcomes, Byar above) for cost per outcome. The data are "
             "observational, so the intervals cover sampling noise only, not differences between audiences or periods.",
             "",
             f"Funded placements with a secondary interval: {len(readings)}. Straddling the limit: "
             f"{readings.count('interval straddles the limit')}; wholly passing: "
             f"{readings.count('interval wholly passes')}."]
    states = ("traced", "partly", "untraced", "unattributed")
    lines += ["", "## Claim provenance", "",
              "Sentences in rationales, recommendations and findings, by whether their figures or record IDs "
              "resolve to records. This locates support; it does not prove the wording.", "",
              "| kind | " + " | ".join(states) + " |", "| --- | --- | --- | --- | --- |",
              *[f"| {kind} | " + " | ".join(str(claims[(kind, s)]) for s in states) + " |"
                for kind in sorted({k for k, _ in claims})]]
    (out / "analysis.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines[2:]))


if __name__ == "__main__":
    main()
