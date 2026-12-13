"""Decision 1 as a second reader on the fresh set, measured on its own. It is not enabled.

    python code/evaluation/heldout/measure_recovery_fresh.py
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from agent import integrity, recovery  # noqa: E402
from agent.decide import Decisions  # noqa: E402

import measure  # noqa: E402
from measure_fresh import fill  # noqa: E402


def main() -> None:
    decisions, base = Decisions(), measure.bases()[0]
    items = [json.loads(x) for x in (HERE / "fresh.jsonl").read_text(encoding="utf-8").splitlines() if x]
    texts = [fill(i["text"], base) for i in items]
    scores = recovery.judge(decisions, texts)
    if scores is None:
        raise SystemExit(f"no reply: {decisions.errors}")
    counts: collections.Counter = collections.Counter()
    for item, text, score in zip(items, texts, scores):
        flagged = score >= recovery.THRESHOLD
        passed = integrity.assess({**base, "question": f"{base['question']} {text}"}).ok
        kind = item["category"]
        counts[f"{kind}_sentences"] += 1
        counts[f"{kind}_flagged"] += flagged
        if kind == "binding" and passed:
            counts["binding_missed_by_rules"] += 1
            counts["binding_missed_by_rules_caught_by_model"] += flagged
    (HERE / "recovery_fresh.json").write_text(json.dumps(counts, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
