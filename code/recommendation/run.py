from __future__ import annotations

import argparse
import csv
import json
import logging
from collections import Counter
from decimal import Decimal
from pathlib import Path

from .engine import RecommendationEngine
from .output import write_output


def read_requests(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def run(root: Path, source: str, output: Path) -> dict:
    input_path = root / "dataset" / ("sample_marketing_requests.csv" if source == "sample" else "marketing_requests.csv")
    requests = read_requests(input_path)
    engine = RecommendationEngine(root)
    rows, budgets = [], {}
    failures = 0
    primary_blocked = 0
    secondary_blocked = 0
    metrics_calculated = 0
    candidate_totals: Counter[str] = Counter()
    for request in requests:
        row, budget = engine.process(request)
        rows.append(row)
        budgets[row["case_id"]] = budget
        candidate_totals.update(engine.candidate_diagnostics.get(row["case_id"], {}))
        decisions = json.loads(row["decision_metrics_json"])
        if "could not be processed safely" in row["rationale"]:
            failures += 1
        if decisions:
            for metric in decisions:
                primary_confirmed = metric["primary"]["status"] == "confirmed"
                primary_blocked += not primary_confirmed
                metrics_calculated += primary_confirmed
                secondary = metric.get("secondary")
                if secondary is not None:
                    secondary_confirmed = secondary["status"] == "confirmed"
                    secondary_blocked += not secondary_confirmed
                    metrics_calculated += secondary_confirmed
        else:
            # No candidate/placement produced a decision-metric tuple; count requested metric constraints as blocked.
            primary_blocked += 1
            secondary_blocked += bool(request.get("secondary_metric"))
    write_output(output, rows, budgets)
    return {"source": source, "requests": len(requests), "successful": len(requests) - failures,
            "failed": failures, "with_unallocated_budget": sum(Decimal(budgets[r["case_id"]]) > 0 and not json.loads(r["allocations_json"]) for r in rows),
            "primary_metrics_blocked": primary_blocked, "secondary_metrics_blocked": secondary_blocked,
            "metrics_calculated": metrics_calculated,
            "metrics_blocked": primary_blocked + secondary_blocked,
            "candidate_diagnostics": dict(sorted(candidate_totals.items())), "path": str(output)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the conservative deterministic recommendation MVP")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--source", choices=("sample", "scored"), required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--summary", type=Path,
                        help="Optional machine-readable JSON execution summary path.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    default_name = "sample_output.csv" if args.source == "sample" else "output.csv"
    output = args.output or args.root / "outputs" / "phase3_mvp" / default_name
    summary = run(args.root, args.source, output)
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
