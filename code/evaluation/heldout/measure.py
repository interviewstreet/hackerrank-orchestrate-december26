"""Append each held-out sentence to real requests and see what the submitted parser and the integrity check do.

    python code/evaluation/heldout/measure.py wording.jsonl [--show]
"""
from __future__ import annotations

import collections
import functools
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from agent import integrity, textrules  # noqa: E402
from agent.data import read_requests  # noqa: E402

BASES = 8  # plain requests (no special rule) spread over the file


@functools.lru_cache(maxsize=None)
def bases() -> list[dict]:
    plain = [r for r in read_requests() if integrity.assess(r).ok and textrules.parse_request(r)["family"] == "greedy"
             and not integrity.assess(r).constraints and r["secondary_operator"] == "<="]
    return plain[:: max(1, len(plain) // BASES)][:BASES]


def rule_keys(spec: dict) -> dict:
    """The parts of a parsed request that can change money or clearance."""
    names = ("family", "shared_cap", "ad_values", "min_outcomes", "per_market_cap", "zero_metric", "test_only_if_zero",
             "placement_requirement", "request_condition", "crop_top_pct", "test_floor", "worst_case", "bundle")
    return {k: spec[k] for k in names if k in spec}


def measure(path: Path, show: bool = False) -> dict:
    items = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]
    totals: collections.Counter = collections.Counter()
    missed, noisy = [], []
    for item in items:
        for base in bases():
            row = {**base, "question": f"{base['question']} {item['text']}"}
            if item["key"] == "budget":  # state the same figure in the field, so this is a plain restatement
                row["budget_usd"] = "500"
            if item["key"] == "secondary_limit":
                row["secondary_limit_pct"] = "6"
            changed = rule_keys(textrules.parse_request(row)) != rule_keys(textrules.parse_request(
                {**row, "question": base["question"]}))
            report = integrity.assess(row)
            binding = item["category"] != "context" and item["key"] not in ("budget", "secondary_limit")
            kind = "binding" if binding else "restatement" if item["category"] != "context" else "context"
            totals[kind] += 1
            if binding:
                totals["baseline_silently_ignored"] += not changed
                if not report.ok:
                    totals["improved_abstained"] += 1
                elif changed:
                    totals["improved_applied"] += 1
                else:
                    totals["improved_silently_ignored"] += 1
                    missed.append(item["text"])
            elif not report.ok:
                totals[f"improved_unnecessary_{kind}"] += 1
                noisy.append(item["text"])
    result = {"file": path.name, "sentences": len(items), "bases": len(bases()), **totals}
    if show:
        for label, found in (("MISSED", missed), ("UNNECESSARY", noisy)):
            for text in dict.fromkeys(found):
                print(label, found.count(text), text)
    return result


if __name__ == "__main__":
    print(json.dumps(measure(HERE / sys.argv[1], "--show" in sys.argv), indent=1))
