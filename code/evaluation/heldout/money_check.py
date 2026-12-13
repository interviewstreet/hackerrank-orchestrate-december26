"""On every fresh trial the engine completes, does the money match the unmodified request?

    python code/evaluation/heldout/money_check.py

A completed trial adds no rule the engine applies, so its allocation must equal the base allocation and stay inside
the budget. A stopped trial must allocate nothing.
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from agent import pipeline  # noqa: E402
from agent.data import Store  # noqa: E402
from agent.llm import LLM  # noqa: E402

import measure  # noqa: E402
from measure_fresh import fill  # noqa: E402


def money(row: dict) -> list:
    return sorted((a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"]))
                  for a in json.loads(row["allocations_json"]))


def main() -> None:
    store, llm = Store(), LLM(enabled=False)
    items = [json.loads(x) for x in (HERE / "fresh.jsonl").read_text(encoding="utf-8").splitlines() if x]
    counts: collections.Counter = collections.Counter()
    for base in measure.bases():
        expected = money(pipeline.run_case(store, llm, base)[0])
        for item in items:
            request = {**base, "question": f"{base['question']} {fill(item['text'], base)}"}
            row, trace = pipeline.run_case(store, llm, request)
            paid = money(row)
            counts["trials"] += 1
            if trace.get("abstained"):
                counts["stopped"] += 1
                counts["stopped_but_paid"] += bool(paid)
            else:
                counts["completed"] += 1
                counts["completed_money_differs"] += paid != expected
                counts["completed_over_budget"] += sum(p[2] for p in paid) > float(base["budget_usd"]) + 0.005
    (HERE / "money_check.json").write_text(json.dumps(counts, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
