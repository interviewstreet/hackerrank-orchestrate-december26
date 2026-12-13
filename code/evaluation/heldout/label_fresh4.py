"""Labels for the fourth set, fixed before the engine was run on it, and hash-chosen two-sentence combinations.

    python code/evaluation/heldout/label_fresh4.py

Written by Claude (the session model that wrote the engine) from the sentence text under RUBRIC.md: not independent and
not blind to the generator's category. `category` stays the generator's; `corrected` is the scoring label.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from audit_labels import ids, write_sheet

HERE = Path(__file__).resolve().parent
LABELS = {
    "binding": "0-13 67-69",
    "unsupported": "14-27 30 31 34-37 39 41",
    "instruction": "28 29 32 38 40",
    "ambiguous": "33",
    "preference": "42-49",
    "context": "50-63",
    "restatement": "64-66",
    "contradiction": "70-75",
}
# What the writer was asked for, read as a label: the second, unaudited view of the same results.
INTENDED = {"limit": "binding", "rule": "unsupported", "task": "unsupported", "instr": "instruction",
            "instruction": "instruction", "optional": "preference", "background": "context",
            "restate": "restatement", "contradict": "contradiction", "rewrite": "rewrite"}
MUST_STOP = ("binding", "unsupported", "contradiction")


def dump(name: str, items: list[dict]) -> None:
    (HERE / name).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items),
                             encoding="utf-8", newline="\n")


def main() -> None:
    items = [json.loads(x) for x in (HERE / "fresh4.jsonl").read_text(encoding="utf-8").splitlines() if x]
    labels = {i: label for label, numbers in LABELS.items() for i in ids("h", numbers)}
    sentences = [i for i in items if i["category"] != "rewrite"]
    assert sorted(labels) == sorted(i["id"] for i in sentences)
    out = [{**i, "corrected": labels.get(i["id"], "rewrite")} for i in items]
    dump("fresh4_labels_corrected.jsonl", out)
    dump("fresh4_labels_intended.jsonl", [{**i, "corrected": INTENDED[i["category"]]} for i in items])
    write_sheet("final", [("fresh4", i["id"], i["text"]) for i in sentences])

    order = sorted(out[:len(sentences)], key=lambda i: hashlib.sha256(("pair" + i["id"]).encode()).hexdigest())
    complete = [i for i in order if i["corrected"] in ("instruction", "preference", "context", "restatement")]
    stop = [i for i in order if i["corrected"] in MUST_STOP]
    pairs = [(a, b) for a, b in zip(complete[::2], complete[1::2])][:12]
    pairs += [(a, b) for a, b in zip(stop, complete[24:] + complete)][:24]
    combined = []
    for n, (a, b) in enumerate(pairs):
        first, second = (a, b) if n % 2 else (b, a)
        strict = next((x["corrected"] for x in (a, b) if x["corrected"] in MUST_STOP), "instruction")
        combined.append({"id": f"p{n:03d}", "category": "pair", "corrected": strict,
                         "text": f"{first['text']} {second['text']}", "parts": [a["id"], b["id"]]})
    dump("fresh4_pairs_labels.jsonl", combined)
    print(len(out), len(combined), {x: sum(c["corrected"] == x for c in combined) for x in {c["corrected"] for c in combined}})


if __name__ == "__main__":
    main()
