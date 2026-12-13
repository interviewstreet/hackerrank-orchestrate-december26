from __future__ import annotations

import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path

from recommendation.output import OUTPUT_COLUMNS


def evaluate(root: Path, output_path: Path, report_path: Path) -> dict[str, int]:
    with (root / "dataset/marketing_requests.csv").open(encoding="utf-8-sig", newline="") as stream:
        requests = list(csv.DictReader(stream))
    with output_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        exact_header = reader.fieldnames == OUTPUT_COLUMNS
    by_case = {row["case_id"]: row for row in rows}
    duplicate_output_cases = len(rows) - len(by_case)
    verdicts = []
    passed = 0
    for request in requests:
        case_id = request["case_id"]
        row = by_case.get(case_id)
        checks = []
        if row is None:
            verdict, reason = "FAIL", "No output row exists for this scored request."
        else:
            try:
                allocations = json.loads(row["allocations_json"])
                metrics = json.loads(row["decision_metrics_json"])
                references = json.loads(row["evidence_refs_json"])
                all_arrays = [json.loads(row[column]) for column in OUTPUT_COLUMNS if column.endswith("_json")]
                arrays_typed = all(isinstance(value, list) for value in all_arrays)
            except (KeyError, json.JSONDecodeError):
                allocations, metrics, references, arrays_typed = [], [], [], False
            budget = Decimal(request["budget_usd"])
            left = Decimal(row["unallocated_budget_usd"])
            checks.append((exact_header, "exact eight-column challenge schema"))
            checks.append((duplicate_output_cases == 0 and len(rows) == len(requests), "one output row per scored request"))
            checks.append((arrays_typed, "all JSON fields parse as arrays"))
            checks.append((request["case_id"] == row["case_id"], "case coverage"))
            checks.append((not allocations and left == budget, "unsupported spend remains fully unallocated"))
            checks.append((bool(references) and any(ref.get("source_id") == case_id for ref in references),
                           "request evidence reference is present"))
            checks.append((all(m.get("primary", {}).get("status") != "confirmed" for m in metrics),
                           "no unapproved primary metric is marked confirmed"))
            checks.append(("not calculable" in row["rationale"].lower(), "rationale states the primary metric blocker"))
            failed = [description for ok, description in checks if not ok]
            verdict = "PASS" if not failed else "FAIL"
            reason = ("Evidence: request and source references are present. Reasoning: the primary metric remains unapproved/unavailable. "
                      "Decision: no spend is assigned; the full request budget remains unallocated." if not failed else
                      "Failed checks: " + "; ".join(failed))
        passed += verdict == "PASS"
        verdicts.append(f"| {case_id} | {verdict} | {reason} |")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("# Phase 3C Evaluation\n\n"
                           "This deterministic evaluator checks each scored request for output coverage/schema, valid JSON arrays, "
                           "a source reference to the request, unavailable status for unapproved primary metrics, and full budget abstention. "
                           "A PASS means the conservative abstention matches current metric/capacity readiness; it does not claim campaign performance.\n\n"
                           "| Case | Verdict | Evidence, reasoning, decision |\n|---|---|---|\n" + "\n".join(verdicts) + "\n",
                           encoding="utf-8", newline="\n")
    return {"requests": len(requests), "output_rows": len(rows), "duplicate_output_cases": duplicate_output_cases,
            "passed": passed, "failed": len(requests) - passed, "exact_header": int(exact_header)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate every Phase 3C scored request")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    outdir = args.root / "outputs/phase3c"
    report = args.root / "code/evaluation/evaluation.md"
    print(json.dumps(evaluate(args.root, args.output or outdir / "output.csv", report), indent=2))


if __name__ == "__main__":
    main()
