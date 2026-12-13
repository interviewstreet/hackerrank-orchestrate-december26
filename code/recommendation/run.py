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
from llm.context import build_reasoning_context
from llm.pipeline import LLMReasoningPipeline, enrich_output_row
from llm.provider import provider_from_env


def read_requests(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def run(root: Path, source: str, output: Path, *, llm_enabled: bool = False,
        llm_model: str | None = None, llm_timeout: float = 30, llm_retries: int = 2,
        llm_provider=None) -> dict:
    input_path = root / "dataset" / ("sample_marketing_requests.csv" if source == "sample" else "marketing_requests.csv")
    requests = read_requests(input_path)
    engine = RecommendationEngine(root)
    pipeline = None
    provider = None
    llm_summary = None
    if llm_enabled:
        provider = llm_provider or provider_from_env(model=llm_model, timeout=llm_timeout, retries=llm_retries)
        pipeline = LLMReasoningPipeline(provider)
        llm_summary = {
            "enabled": True,
            "provider_status": "available" if provider.available else "disabled_or_unavailable",
            "provider_model": getattr(provider, "model", "unknown"),
            "requests_processed": 0,
            "requests_attempted": 0,
            "successful_responses": 0,
            "schema_failures": 0,
            "evidence_validation_failures": 0,
            "provider_errors": 0,
            "fallback_responses": 0,
            "requests_with_recommendations": 0,
            "requests_with_experiment_proposals": 0,
            "request_failures": [],
        }
    rows, budgets = [], {}
    failures = 0
    primary_blocked = 0
    secondary_blocked = 0
    metrics_calculated = 0
    candidate_totals: Counter[str] = Counter()
    for request in requests:
        row, budget = engine.process(request)
        if pipeline is not None:
            llm_summary["requests_processed"] += 1
            try:
                context = build_reasoning_context(request, row, engine.last_reasoning_context)
                outcome = pipeline.reason(context)
            except Exception as exc:
                outcome = None
                llm_summary["fallback_responses"] += 1
                llm_summary["request_failures"].append({
                    "case_id": request.get("case_id"),
                    "errors": [{"code": "reasoning_pipeline_error", "path": "pipeline", "message": str(exc)}],
                })
            if outcome is not None:
                llm_summary["requests_attempted"] += int(outcome.attempts > 0)
                llm_summary["schema_failures"] += outcome.schema_failures
                llm_summary["evidence_validation_failures"] += outcome.evidence_validation_failures
                llm_summary["provider_errors"] += outcome.provider_errors
                llm_summary["fallback_responses"] += int(outcome.fallback)
                if outcome.response is not None:
                    try:
                        row = enrich_output_row(row, outcome.response)
                        llm_summary["successful_responses"] += 1
                        llm_summary["requests_with_recommendations"] += bool(outcome.response.recommendations)
                        llm_summary["requests_with_experiment_proposals"] += bool(outcome.response.experiment_proposals)
                    except Exception as exc:
                        llm_summary["fallback_responses"] += 1
                        llm_summary["request_failures"].append({
                            "case_id": request.get("case_id"),
                            "errors": [{"code": "output_enrichment_error", "path": "output", "message": str(exc)}],
                        })
                if outcome.fallback:
                    llm_summary["request_failures"].append({
                        "case_id": request.get("case_id"),
                        "errors": list(outcome.errors) or [{"code": "fallback", "path": "provider", "message": outcome.fallback_reason or "LLM unavailable."}],
                        "fallback_reason": outcome.fallback_reason,
                    })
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
    summary = {"source": source, "requests": len(requests), "successful": len(requests) - failures,
            "failed": failures, "with_unallocated_budget": sum(Decimal(budgets[r["case_id"]]) > 0 and not json.loads(r["allocations_json"]) for r in rows),
            "primary_metrics_blocked": primary_blocked, "secondary_metrics_blocked": secondary_blocked,
            "metrics_calculated": metrics_calculated,
            "metrics_blocked": primary_blocked + secondary_blocked,
            "candidate_diagnostics": dict(sorted(candidate_totals.items())), "path": str(output)}
    if llm_summary is not None:
        summary["llm"] = llm_summary
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the conservative deterministic recommendation MVP")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--source", choices=("sample", "scored"), required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--summary", type=Path,
                        help="Optional machine-readable JSON execution summary path.")
    parser.add_argument("--llm-enabled", action="store_true", help="Opt in to evidence-grounded LLM reasoning.")
    parser.add_argument("--llm-model", help="Model name for the OpenAI-compatible provider.")
    parser.add_argument("--llm-timeout", type=float, default=30, help="Provider timeout in seconds (default: 30).")
    parser.add_argument("--llm-retries", type=int, default=2, help="Provider retries for transient errors (default: 2).")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    default_name = "sample_output.csv" if args.source == "sample" else "output.csv"
    output = args.output or args.root / "outputs" / "phase3_mvp" / default_name
    summary = run(args.root, args.source, output, llm_enabled=args.llm_enabled,
                  llm_model=args.llm_model, llm_timeout=args.llm_timeout, llm_retries=args.llm_retries)
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
