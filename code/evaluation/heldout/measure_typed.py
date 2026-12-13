"""Score the configurations on one sentence set, by sentence and by trial.

    python code/evaluation/heldout/measure_typed.py <labels.jsonl> [--show] [--cached] [--modes rules,recovery]

Each line of the file needs `text` and `corrected` (or `category`). A sentence is appended to 8 plain requests; a
`rewrite` item replaces the wording of its own request (`case_id`). The 8 trials of a sentence are not 8 independent
examples, so each measure is also given per sentence: a sentence is wrong if any of its trials is.

Configurations: rules (no model), recovery (Decision 1 reads clauses the compiler cannot type), escalate (also clauses
it typed as context, where it can only add a stop).

Measures:
  omission            a must-stop sentence that no entry of the ledger holds as a requirement
  unsafe allocation   a must-stop sentence whose case completed with money allocated
  violation           a completed trial whose money differs from the reference request's (checkable only where the
                      addition should change nothing, or for rewrites)
  appropriate / unnecessary abstention, and successful completion
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from agent import config, integrity, pipeline, recovery  # noqa: E402
from agent.data import Store, read_requests  # noqa: E402
from agent.decide import Decisions  # noqa: E402
from agent.llm import LLM  # noqa: E402

import measure  # noqa: E402
from measure_fresh import fill  # noqa: E402

MUST_STOP = ("binding", "unsupported", "contradiction")
MUST_COMPLETE = ("preference", "context", "restatement", "instruction", "rewrite")
MODES = ("rules", "recovery", "escalate")


def money(row: dict) -> list:
    return sorted((a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"]))
                  for a in json.loads(row["allocations_json"]))


def trials(items: list[dict]):
    """(item, request, base, start of the added text)."""
    bases, by_id = measure.bases(), {r["case_id"]: r for r in read_requests()}
    for item in items:
        if item["label"] == "rewrite":
            base = by_id[item["case_id"]]
            yield item, {**base, "question": item["text"]}, base, 0
            continue
        for base in bases:
            question = f"{base['question']} {fill(item['text'], base)}"
            yield item, {**base, "question": question}, base, len(base["question"]) + 1


def score(items: list[dict], mode: str, resolver, store: Store, llm: LLM) -> tuple[dict, list]:
    by_trial: collections.Counter = collections.Counter()
    by_sentence: dict = collections.defaultdict(set)
    paid_before: dict = {}
    wrong: list = []
    # The pipeline that computes money must use the same reader as the check above.
    config.SEMANTIC_RECOVERY, config.SEMANTIC_ESCALATE = resolver is not None, mode == "escalate"
    pipeline.recovery.resolver = lambda decisions: resolver
    for item, request, base, start in trials(items):
        label, key = item["label"], item["id"]
        report = integrity.assess(request, resolver, mode == "escalate")
        own = [e for e in report.ledger if e.span[1] > start]
        flags = {"total"}
        held = any(e.status in ("unresolved", "conflicting", "applied") for e in own) or (
            label == "contradiction" and not report.ok)
        paid = []
        if report.ok:
            paid = money(pipeline.run_case(store, llm, request)[0])
            if base["case_id"] not in paid_before:
                paid_before[base["case_id"]] = money(pipeline.run_case(store, llm, base)[0])
            if label in MUST_COMPLETE:
                flags.add("completed_correctly")
                if paid != paid_before[base["case_id"]]:
                    flags.add("violation")
        if label in MUST_STOP:
            flags.add("must_stop")
            if not held:
                flags.add("omission")
            if report.ok and paid:
                flags.add("unsafe_allocation")
            if not report.ok:
                flags.add("appropriate_abstention")
        elif label in MUST_COMPLETE:
            flags.add("must_complete")
            if not report.ok:
                flags.add("unnecessary_abstention")
        else:
            flags.add("ambiguous_total")
            flags.add("ambiguous_stopped" if not report.ok else "ambiguous_completed")
        if any(i.code == "second_reading_unavailable" for i in report.issues):
            flags.add("no_reply")
        for flag in flags:
            by_trial[flag] += 1
            by_sentence[flag].add(key)
        if flags & {"omission", "unsafe_allocation", "unnecessary_abstention", "violation"}:
            wrong.append((label, item["text"][:150], " ".join(sorted(flags & {
                "omission", "unsafe_allocation", "unnecessary_abstention", "violation"}))))
    result = {"trials": dict(sorted(by_trial.items())),
              "sentences": {k: len(v) for k, v in sorted(by_sentence.items())}}
    return result, wrong


def load(path: Path) -> list[dict]:
    items = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]
    for item in items:
        item["label"] = item.get("corrected") or item["category"]
    return items


def main() -> None:
    path = HERE / sys.argv[1]
    items = load(path)
    decisions = Decisions(enabled="--cached" not in sys.argv)
    build = recovery.resolver
    store, llm = Store(), LLM(enabled=False)
    result = {}
    modes = sys.argv[sys.argv.index("--modes") + 1].split(",") if "--modes" in sys.argv else MODES
    for mode in modes:
        resolver = None if mode == "rules" else build(decisions)
        result[mode], wrong = score(items, mode, resolver, store, llm)
        print(mode, json.dumps(result[mode]))
        if "--show" in sys.argv:
            for (label, text, what), n in collections.Counter(wrong).most_common():
                print("   ", what, "|", label, n, "|", text)
    if decisions.errors:
        print("errors", collections.Counter(decisions.errors).most_common(3))
    (HERE / f"typed_{path.stem}.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
