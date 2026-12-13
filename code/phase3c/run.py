from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from recommendation.run import run as run_recommendations

from .evaluate import evaluate
from .reports import build_phase3c_reports


def run_phase3c(root: Path, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    sample = run_recommendations(root, "sample", output_dir / "sample_output.csv")
    scored = run_recommendations(root, "scored", output_dir / "output.csv")
    summary = build_phase3c_reports(root, output_dir, output_dir / "output.csv")
    summary["sample_requests"] = sample["requests"]
    with (output_dir / "sample_output.csv").open(encoding="utf-8-sig", newline="") as stream:
        summary["sample_allocations"] = sum(len(json.loads(row["allocations_json"])) for row in csv.DictReader(stream))
    summary["scored_run_failures"] = scored["failed"]
    summary["evaluation"] = evaluate(root, output_dir / "output.csv", root / "code/evaluation/evaluation.md")
    (output_dir / "phase3c_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Phase 3C allocation and audit outputs")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    out = args.output_dir or args.root / "outputs/phase3c"
    print(json.dumps(run_phase3c(args.root, out), indent=2))


if __name__ == "__main__":
    main()
