"""Corrected labels for the two earlier held-out sets, kept beside the generator's own categories (never overwritten).

    python code/evaluation/heldout/audit_labels.py

Written by Claude (the session model that wrote the engine) from the sentence text under RUBRIC.md. It is not blind
(engine outputs for these sets had been seen) and not independent. Also writes the blinded sheet for a human labeller.
"""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent


def ids(prefix: str, numbers: str) -> list[str]:
    out = []
    for part in numbers.split():
        a, _, b = part.partition("-")
        out += [f"{prefix}{n:03d}" for n in range(int(a), int(b or a) + 1)]
    return out


# Everything not listed keeps the default of its block.
AUDIT = {
    "fresh3": {
        "binding": "7 16 20-22 24-26 28-32 34-37 39 40-44 46-56 58 65",
        "unsupported": "27 33 38 45 57 59",
        "ambiguous": "0 1 3 4 9 18 23",
        "context": "2 5 6 8 10-15 17 19 80-103",
        "restatement": "60-64 66-69",
        "contradiction": "70-79",
        "preference": "104-117",
    },
    "fresh": {
        "binding": "2 4 5 7 9 10 12 14-16 18 20 22 25 28 30 31 33-35 38-40 44",
        "unsupported": "13 24 43",
        "ambiguous": "0 1 6 8 19 21 29 47",
        "restatement": "3 11 17 23 26 27 32 36 37 41 42 45 46 72-85",
        "context": "48-71",
        "contradiction": "86-99",
    },
}


def main() -> None:
    sheet = []
    for name, blocks in AUDIT.items():
        items = [json.loads(x) for x in (HERE / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if x]
        items = [i for i in items if i["category"] != "rewrite"]
        labels = {i: label for label, numbers in blocks.items() for i in ids(name == "fresh3" and "g" or "f", numbers)}
        assert sorted(labels) == sorted(i["id"] for i in items), (name, set(i["id"] for i in items) ^ set(labels))
        out = [{"id": i["id"], "original": i["category"], "corrected": labels[i["id"]], "text": i["text"]}
               for i in items]
        (HERE / f"{name}_labels_corrected.jsonl").write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in out), encoding="utf-8", newline="\n")
        sheet += [(name, x["id"], x["text"]) for x in out]
    write_sheet("earlier", sheet)


def write_sheet(tag: str, rows: list[tuple[str, str, str]]) -> None:
    """Shuffled sentences under opaque numbers for the labeller; the key to the originals goes in a separate file."""
    random.Random(2026).shuffle(rows)
    for path, header, body in (
            (f"blind_sheet_{tag}.csv", ["item", "sentence", "label"], [[n, r[2], ""] for n, r in enumerate(rows, 1)]),
            (f"blind_sheet_{tag}_key.csv", ["item", "set", "id"], [[n, r[0], r[1]] for n, r in enumerate(rows, 1)])):
        if path.endswith("_key.csv") or not (HERE / path).exists():  # never overwrite a sheet someone may have filled
            with open(HERE / path, "w", encoding="utf-8", newline="") as handle:
                csv.writer(handle).writerows([header, *body])


if __name__ == "__main__":
    main()
