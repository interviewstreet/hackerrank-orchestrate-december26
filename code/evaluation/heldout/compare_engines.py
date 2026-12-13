"""Run an earlier integrity engine (deterministic, no model) over a sentence set, to see what changed.

    python code/evaluation/heldout/compare_engines.py <labels.jsonl> <dir holding the earlier agent/ package>
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, sys.argv[2])

from agent import integrity  # noqa: E402  (the earlier engine, imported before anything can pick up the new one)

sys.path.append(str(HERE))
from measure_typed import MUST_COMPLETE, MUST_STOP, load, trials  # noqa: E402

path = HERE / sys.argv[1]
by_trial: collections.Counter = collections.Counter()
by_sentence: dict = collections.defaultdict(set)
for item, request, _, _ in trials(load(path)):
    stopped = not integrity.assess(request).ok
    label = item["label"]
    flags = []
    if label in MUST_STOP:
        flags = ["must_stop", "allocated_despite_requirement"][: 1 + (not stopped)]
    elif label in MUST_COMPLETE:
        flags = ["must_complete", "unnecessary_abstention"][: 1 + stopped]
    for flag in flags:
        by_trial[flag] += 1
        by_sentence[flag].add(item["id"])
    if item["label"] == "rewrite":
        by_trial["rewrites"] += 1
        by_trial["rewrites_stopped"] += stopped
result = {"trials": dict(sorted(by_trial.items())), "sentences": {k: len(v) for k, v in sorted(by_sentence.items())}}
(HERE / f"engine_round2_{path.stem}.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(result))
