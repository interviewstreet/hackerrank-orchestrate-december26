import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import sys
from pathlib import Path
from typing import Optional

CODE_DIR = Path(__file__).resolve().parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import config
from tools.brief_retriever import BriefRetriever
from tools.evidence_retriever import EvidenceRetriever
from agent.usage_tracker import UsageTracker
from agent.llm_client import GeminiLLMClient
from agent.multimodal_inspector import MultimodalCreativeInspector
from agent.llm_reasoner import LLMReasoner
from agent.orchestrator import CampaignOrchestrator
from validation.output_validator import validate_case_output


def run_pipeline(
    input_csv: Path,
    output_csv: Path,
    trace_jsonl: Optional[Path] = None,
    use_llm: Optional[bool] = None,
    limit: Optional[int] = None,
    model_name: str = "gemini-3.5-flash",
    workers: int = 1,
) -> dict:
    brief_ret = BriefRetriever()
    ev_ret = EvidenceRetriever()
    tracker = UsageTracker(provider="google-gemini", model=model_name)

    enable_llm = (config.LLM_ENABLED and bool(config.GEMINI_API_KEY)) if use_llm is None else use_llm
    reasoner = None
    if enable_llm:
        client = GeminiLLMClient(model=model_name, timeout_seconds=30.0, usage_tracker=tracker)
        mm_inspector = MultimodalCreativeInspector(model=model_name, usage_tracker=tracker)
        reasoner = LLMReasoner(client, multimodal_inspector=mm_inspector)

    orchestrator = CampaignOrchestrator(brief_ret, ev_ret, tracker, llm_reasoner=reasoner)

    with open(input_csv, "r", encoding="utf-8", newline="") as f:
        requests = list(csv.DictReader(f))
    if limit is not None:
        requests = requests[:limit]

    if enable_llm and workers > 1 and len(requests) > 1:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            raw_results = list(ex.map(orchestrator.process_request, requests))
    else:
        raw_results = [orchestrator.process_request(req) for req in requests]

    rows = []
    trace_meta = []
    validation_errors = {}

    for req, full_row in zip(requests, raw_results):
        llm_status = full_row.pop("_llm_status", "deterministic_only")
        model_used = full_row.pop("_model_used", "evidence-engine-v1")
        trajectory = full_row.pop("_trajectory", [])
        trace_meta.append((llm_status, model_used, trajectory))

        errs = validate_case_output(ev_ret, req, full_row)
        if errs:
            validation_errors[req["case_id"]] = errs
        rows.append(full_row)

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(output_csv, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=config.OUTPUT_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    if trace_jsonl is not None:
        trace_jsonl.parent.mkdir(parents=True, exist_ok=True)
        with open(trace_jsonl, "w", encoding="utf-8", newline="\n") as tf:
            for req, row, (st, mu, traj) in zip(requests, rows, trace_meta):
                rec = {
                    "case_id": req["case_id"],
                    "campaign_id": req["campaign_id"],
                    "as_of": req["as_of"],
                    "objective": req["objective"],
                    "llm_status": st,
                    "model_used": mu,
                    "tool_trajectory": traj,
                    "allocations": json.loads(row["allocations_json"]),
                    "unallocated_budget_usd": row["unallocated_budget_usd"],
                    "validation_errors": validation_errors.get(req["case_id"], []),
                }
                tf.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return {
        "total_requests": len(requests),
        "validation_error_cases": len(validation_errors),
        "validation_errors": validation_errors,
        "usage": tracker.to_dict(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run HackerRank Orchestrate Dec 2026 campaign agent.")
    parser.add_argument("--input", type=Path, default=config.MARKETING_REQUESTS_CSV)
    parser.add_argument("--output", type=Path, default=config.OUTPUT_CSV)
    parser.add_argument("--sample", action="store_true", help="Run on sample_marketing_requests.csv")
    parser.add_argument("--trace", type=Path, default=config.EVALUATION_DIR / "scored_traces.jsonl")
    parser.add_argument("--no-llm", action="store_true", help="Disable Gemini LLM and use deterministic fallback only")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of requests processed")
    parser.add_argument("--model", type=str, default="gemini-3.5-flash", help="Primary Gemini model name")
    parser.add_argument("--workers", type=int, default=1, help="Concurrent workers for LLM requests (default 1)")
    args = parser.parse_args()

    in_path = config.SAMPLE_MARKETING_REQUESTS_CSV if args.sample else args.input
    out_path = (config.CODE_DIR / "sample_generated_output.csv") if args.sample else args.output
    trace_path = args.trace

    summary = run_pipeline(
        in_path,
        out_path,
        trace_path,
        use_llm=(False if args.no_llm else None),
        limit=args.limit,
        model_name=args.model,
        workers=args.workers,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
