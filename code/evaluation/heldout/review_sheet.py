"""A blind labelling sheet for a second reviewer, and the score once it is filled in.

    python code/evaluation/heldout/review_sheet.py make     # writes review_sheet.csv with no engine output
    python code/evaluation/heldout/review_sheet.py score    # compares the filled sheet with the engine

The reviewer answers one question per row: does `added_sentence` change which ads may be funded, how much is spent, or
what the creative may show, given the request's fields? Answer yes or no; write `restates` or `conflicts` instead when
it only repeats or contradicts a field. Labels must come from someone who has not read the engine.
"""
from __future__ import annotations

import collections
import csv
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from agent import integrity  # noqa: E402

import measure  # noqa: E402
from measure_fresh import fill  # noqa: E402

SHEET = HERE / "review_sheet.csv"
COLUMNS = ["id", "budget_usd", "secondary_metric", "secondary_operator", "secondary_limit_pct", "request",
           "added_sentence", "your_answer", "your_note"]


def trials() -> list[dict]:
    """Each fresh sentence on one base request, in an order that hides the generator's categories."""
    bases = measure.bases()
    items = [json.loads(x) for x in (HERE / "fresh.jsonl").read_text(encoding="utf-8").splitlines() if x]
    found = [(item, bases[n % len(bases)]) for n, item in enumerate(items)]
    random.Random(7).shuffle(found)
    return [{"id": item["id"], **{k: base[k] for k in COLUMNS[1:5]}, "request": base["question"],
             "added_sentence": fill(item["text"], base), "base": base} for item, base in found]


def make() -> None:
    with open(SHEET, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows({**t, "your_answer": "", "your_note": ""} for t in trials())
    print(f"wrote {SHEET.name}: {len(trials())} rows")


def score() -> None:
    with open(SHEET, encoding="utf-8-sig", newline="") as handle:
        answers = {r["id"]: r["your_answer"].strip().lower() for r in csv.DictReader(handle)}
    counts: collections.Counter = collections.Counter()
    for trial in trials():
        answer = answers.get(trial["id"], "")
        if not answer:
            counts["unlabelled"] += 1
            continue
        base = trial["base"]
        stopped = not integrity.assess({**base, "question": f"{base['question']} {trial['added_sentence']}"}).ok
        should_stop = answer in ("yes", "conflicts")
        counts[f"{answer}: {'stopped' if stopped else 'completed'}"] += 1
        counts["agree" if stopped == should_stop else "disagree"] += 1
    print(json.dumps(counts, indent=1))


if __name__ == "__main__":
    {"make": make, "score": score}[sys.argv[1]]()
