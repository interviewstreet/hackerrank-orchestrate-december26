from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

# Add code directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent import CampaignAgent
from data_loader import DatasetStore
from models import CasePlan


def format_json_cell(data: list) -> str:
    """Format list of pydantic models or dicts as compact single-line JSON."""
    raw = [item.model_dump() if hasattr(item, "model_dump") else item for item in data]
    return json.dumps(raw, separators=(",", ":"), ensure_ascii=False)


def write_output_csv(plans: list[CasePlan], output_path: str | Path) -> None:
    headers = [
        "case_id",
        "allocations_json",
        "unallocated_budget_usd",
        "decision_metrics_json",
        "creative_recommendations_json",
        "comparisons_json",
        "evidence_refs_json",
        "rationale",
    ]
    with open(output_path, "w", encoding="utf-8", newline="\n") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(headers)
        for p in plans:
            row = [
                p.case_id,
                format_json_cell(p.allocations),
                p.unallocated_budget_usd,
                format_json_cell(p.decision_metrics),
                format_json_cell(p.creative_recommendations),
                format_json_cell(p.comparisons),
                format_json_cell(p.evidence_refs),
                p.rationale,
            ]
            writer.writerow(row)


def main() -> None:
    parser = argparse.ArgumentParser(description="HackerRank Orchestrate Campaign Agent")
    parser.add_argument("--dataset-dir", default="dataset", help="Path to dataset directory")
    parser.add_argument("--output", default="output.csv", help="Path to write output.csv")
    parser.add_argument("--sample", action="store_true", help="Run on sample requests instead of scored")
    args = parser.parse_args()

    print(f"Initializing Campaign Agent with dataset at '{args.dataset_dir}'...")
    agent = CampaignAgent(args.dataset_dir)

    requests = agent.store.sample_requests if args.sample else agent.store.scored_requests
    print(f"Processing {len(requests)} marketing requests ({'sample' if args.sample else 'scored'})...")

    plans = agent.run_all(requests)
    print(f"Generated {len(plans)} plans. Writing to '{args.output}'...")
    write_output_csv(plans, args.output)
    print(f"Successfully generated {args.output}!")


if __name__ == "__main__":
    main()
