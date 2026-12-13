"""Score an engine on the fresh benchmark.

    python code/evaluation/heldout/measure_fresh.py [--engine DIR] [--show]

A trial is one sentence appended to one of 8 plain requests. `--engine` names a folder holding another `agent` package,
so earlier engines can be scored on the same trials. The submitted parser has no review state: any text it does not
turn into a rule is silently ignored.
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = sys.argv[sys.argv.index("--engine") + 1] if "--engine" in sys.argv else str(HERE.parents[1])
sys.path.insert(0, ENGINE)

from agent import integrity, textrules  # noqa: E402
from agent.data import read_requests  # noqa: E402

import measure  # noqa: E402  (same bases and rule keys as the earlier sets)


def fill(text: str, base: dict) -> str:
    budget, limit = float(base["budget_usd"]), float(base["secondary_limit_pct"])
    metric = " ".join(w for w in base["secondary_metric"].split("_") if w not in ("rate", "share", "eligible"))
    for key, value in (("{other_budget}", f"{budget + 75:g}"), ("{other_limit}", f"{limit + 3:g}"),
                       ("{budget}", f"{budget:g}"), ("{limit}", f"{limit:g}"), ("{metric}", metric)):
        text = text.replace(key, value)
    return text


def main() -> None:
    bases = measure.bases()
    items = [json.loads(x) for x in (HERE / "fresh.jsonl").read_text(encoding="utf-8").splitlines() if x]
    counts: collections.Counter = collections.Counter()
    wrong: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for item in items:
        kind = item["category"]
        for base in bases:
            row = {**base, "question": f"{base['question']} {fill(item['text'], base)}"}
            report = integrity.assess(row)
            counts[f"{kind}_trials"] += 1
            counts[f"{kind}_{report.status}"] += 1
            submitted = measure.rule_keys(textrules.parse_request(row)) != measure.rule_keys(textrules.parse_request(base))
            if kind == "binding":
                counts["binding_submitted_parser_read"] += submitted
                good = not report.ok
            elif kind == "contradict":
                good = not report.ok
                counts["contradict_named_conflicting"] += report.status == "conflicting"
            else:
                good = report.ok
            if not good:
                wrong[kind][item["text"]] += 1
    result = {"sentences": dict(collections.Counter(i["category"] for i in items)), "bases": len(bases),
              **dict(sorted(counts.items())),
              "wrong_trials": {k: sum(v.values()) for k, v in wrong.items()},
              "wrong_sentences": {k: len(v) for k, v in wrong.items()}}
    print(json.dumps(result, indent=1))
    if "--show" in sys.argv:
        for kind, texts in wrong.items():
            for text, n in texts.items():
                print(kind.upper(), n, text)


if __name__ == "__main__":
    main()
