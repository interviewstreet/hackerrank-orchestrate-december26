import argparse
import csv
import json
import sys
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import config
from tools.brief_retriever import BriefRetriever
from tools.evidence_retriever import EvidenceRetriever
from agent.reasoning import UsageTracker
from agent.orchestrator import CampaignOrchestrator
from validation.output_validator import validate_case_output


def run_pipeline(input_csv: Path, output_csv: Path, trace_jsonl: Path = None) -> dict:
    brief_ret = BriefRetriever()
    ev_ret = EvidenceRetriever()
    tracker = UsageTracker()
    orchestrator = CampaignOrchestrator(brief_ret, ev_ret, tracker)

    with open(input_csv, "r", encoding="utf-8", newline="") as f:
        requests = list(csv.DictReader(f))

    rows = []
    validation_errors = {}

    for req in requests:
        row = orchestrator.process_request(req)
        errs = validate_case_output(ev_ret, req, row)
        if errs:
            validation_errors[req["case_id"]] = errs
        rows.append(row)

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(output_csv, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=config.OUTPUT_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    if trace_jsonl is not None:
        trace_jsonl.parent.mkdir(parents=True, exist_ok=True)
        with open(trace_jsonl, "w", encoding="utf-8", newline="\n") as tf:
            for req, row in zip(requests, rows):
                rec = {
                    "case_id": req["case_id"],
                    "campaign_id": req["campaign_id"],
                    "as_of": req["as_of"],
                    "objective": req["objective"],
                    "allocations": json.loads(row["allocations_json"]),
                    "unallocated_budget_usd": row["unallocated_budget_usd"],
                    "validation_errors": validation_errors.get(req["case_id"], []),
                }
                tf.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return {
        "total_requests": len(requests),
        "validation_error_cases": len(validation_errors),
        "validation_errors": validation_errors,
        "usage": {
            "provider": tracker.provider,
            "model": tracker.model,
            "requests_processed": tracker.requests_processed,
            "model_calls": tracker.model_calls,
            "input_tokens": tracker.input_tokens,
            "output_tokens": tracker.output_tokens,
            "estimated_cost_usd": tracker.estimated_cost_usd,
            "fallback_count": tracker.fallback_count,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run HackerRank Orchestrate Dec 2026 campaign agent.")
    parser.add_argument("--input", type=Path, default=config.MARKETING_REQUESTS_CSV)
    parser.add_argument("--output", type=Path, default=config.OUTPUT_CSV)
    parser.add_argument("--sample", action="store_true", help="Run on sample_marketing_requests.csv")
    parser.add_argument("--trace", type=Path, default=config.EVALUATION_DIR / "scored_traces.jsonl")
    args = parser.parse_args()

    in_path = config.SAMPLE_MARKETING_REQUESTS_CSV if args.sample else args.input
    out_path = (config.CODE_DIR / "sample_generated_output.csv") if args.sample else args.output
    trace_path = None if args.sample else args.trace

    summary = run_pipeline(in_path, out_path, trace_path)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
