"""Evaluate an output file: deterministic checks on every case, model review on the risky ones.

    python code/evaluation/main.py                                  # scored run at ./output.csv
    python code/evaluation/main.py --output code/runs/subset/output.csv --judge 8 --report-dir code/runs/subset
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import checks  # noqa: E402
import report  # noqa: E402
import verify_discrete  # noqa: E402


def risk(trace: dict, row: dict) -> int:
    """Higher means more of the answer depends on judgment, so it is worth a model review."""
    if not trace:
        return 0
    steps = {s["step"]: s for s in trace["steps"]}
    spec = steps["parse_request"]["spec"]
    score = 4 * ("creative_gate" in steps) + 3 * ("creative_idea" in steps)
    score += 2 * (spec["family"] != "greedy") + 2 * any(spec.get(k) for k in (
        "shared_cap", "worst_case", "zero_metric", "ad_values", "reference_delivery", "test_floor"))
    return score + (spec["sentences"] >= 7)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", default=str(checks.ROOT / "output.csv"))
    parser.add_argument("--judge", type=int, default=0, help="how many of the riskiest cases to send to the model judge")
    parser.add_argument("--traces", default=str(checks.ROOT / "code" / "traces"), help="traces of that output")
    parser.add_argument("--report-dir", default=str(HERE), help="where evaluation.md and usage_report.md are written")
    args = parser.parse_args()

    with open(args.output, encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        header, rows = reader.fieldnames, list(reader)
    expected_header = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
                       "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]
    scored = {r["case_id"]: r for r in checks.requests()}
    samples = {r["case_id"]: r for r in checks.requests("sample_marketing_requests.csv")}
    pool = scored if all(r["case_id"] in scored for r in rows) else samples

    run_errors = []
    if header != expected_header:
        run_errors.append("header does not match the output contract")
    ids = [r["case_id"] for r in rows]
    if len(ids) != len(set(ids)):
        run_errors.append("duplicate case IDs")
    full_run = Path(args.output).resolve() == (checks.ROOT / "output.csv").resolve()
    if full_run and set(ids) != set(scored):
        run_errors.append(f"coverage: {len(set(scored) - set(ids))} scored cases are missing")

    db = checks.Records()
    traces = {}
    for case_id in ids:
        path = Path(args.traces) / f"{case_id}.json"
        if path.exists():
            traces[case_id] = json.loads(path.read_text(encoding="utf-8"))

    results, optimality = {}, collections.Counter()
    for row in rows:
        request = pool[row["case_id"]]
        problems = checks.check(db, request, row)
        trace = traces.get(row["case_id"])
        if trace:  # independent optimality or priority check of the allocation
            gate = next((s for s in trace["steps"] if s["step"] == "creative_gate"), {"verdicts": {}})
            blocked = {tuple(k.split("|")) for k, v in gate["verdicts"].items() if not v["passes"]}
            method, fault = verify_discrete.check(db, request, row, blocked)
            optimality[method] += 1
            if fault:
                problems.append(f"optimality ({method}): {fault}")
        if trace and not trace["complete"] and trace["output"]["rationale"] == row["rationale"]:
            problems += [f"incomplete: {e}" for e in trace["errors"]]
        results[row["case_id"]] = {"problems": problems, "judge": None}

    if args.judge:
        import judge

        ranked = sorted(rows, key=lambda r: (-risk(traces.get(r["case_id"]), r), r["case_id"]))
        for row in ranked[:args.judge]:
            results[row["case_id"]]["judge"] = judge.review(pool[row["case_id"]], row, traces.get(row["case_id"]))

    report_dir = Path(args.report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    report.write_evaluation(report_dir / "evaluation.md", args.output, results, run_errors, traces)
    report.write_usage(report_dir / "usage_report.md", ids, traces)
    for case_id, result in results.items():
        if result["judge"] and result["judge"]["verdict"] == "not_run":
            print(f"  review not run for {case_id}: {result['judge']['issues'][:1]}")
    print(f"allocation verification: {dict(optimality)}")
    failed = [c for c, r in results.items() if report.verdict(r) == "FAIL"]
    print(f"{len(rows)} cases: {len(rows) - len(failed)} pass, {len(failed)} fail; run-level issues: {run_errors or 'none'}")
    for case_id in failed[:20]:
        r = results[case_id]
        print(" ", case_id, (r["problems"] or r["judge"]["issues"])[:3])
    return 1 if failed or run_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
