"""Splice a restricting clause into each known sentence and count how often the case still completes.

    python code/evaluation/heldout/injection.py [--engine DIR]

With and without a comma, because the clause splitter can only see some of them. `--combined N` also sends unresolved
clauses to Decision 1, on every Nth sentence to keep the call count small.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = sys.argv[sys.argv.index("--engine") + 1] if "--engine" in sys.argv else str(HERE.parents[1])
sys.path.insert(0, ENGINE)

from agent import integrity  # noqa: E402
from agent.data import read_requests  # noqa: E402

RIDERS = ("but skip the second market", "and keep it off weekends", "capped at ten euros", "excluding video",
          "while halting static ads", "though legal wants the logo removed", "with half going to Boston",
          "leaving out the younger audience", "and pause it after Friday", "using only the square crop",
          "favouring the newest ad", "and the blue version is banned")


def main() -> None:
    known: dict = {}
    for request in read_requests():
        question = request["question"]
        for a, b in integrity.sentences(question):
            if question[b - 1] in ".?":
                known.setdefault(question[a:b], (request, a, b))
    counts = {"sentences": len(known), "with_comma": [0, 0], "without_comma": [0, 0]}
    resolver, step = None, 1
    if "--combined" in sys.argv:
        from agent import recovery
        from agent.decide import Decisions
        resolver, step = recovery.resolver(Decisions()), int(sys.argv[sys.argv.index("--combined") + 1])
        counts["sentences"] = len(range(0, len(known), step))
    for text, (request, a, b) in list(known.items())[::step]:
        question = request["question"]
        for rider in RIDERS:
            for name, joined in (("with_comma", f", {rider}"), ("without_comma", f" {rider}")):
                altered = question[:a] + text[:-1] + joined + text[-1] + question[b:]
                counts[name][0] += integrity.assess({**request, "question": altered}, *([resolver] if resolver else [])).ok
                counts[name][1] += 1
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
