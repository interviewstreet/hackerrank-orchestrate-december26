"""Ask Gemini Decision 1, which wrote none of them, whether each recommendation does what its reason says.

    python code/evaluation/creative_judge.py <submitted output.csv> <improved output.csv>

A second opinion, not ground truth: the model sees the caption, the edit and the reason, not the media.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from agent.data import Store  # noqa: E402
from agent.decide import Decisions, noul  # noqa: E402

QUESTIONS = {
    "addresses": "Does the proposed edit actually do what the stated reason says it is for?",
    "concrete": "Could a designer make this edit now without having to ask what exactly to change?",
}


def unique(path: Path) -> dict:
    csv.field_size_limit(10**8)
    found = {}
    with open(path, encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            for item in json.loads(row["creative_recommendations_json"]):
                if item["element"] != "signed placement cue" and not item["proposed_change"].startswith("Keep"):
                    found.setdefault((item["ad_variant_id"], item["proposed_change"]), item)
    return found


def main() -> None:
    store, decisions = Store(), Decisions()
    result = {}
    for name, path in (("submitted", sys.argv[1]), ("improved", sys.argv[2])):
        scores = []
        for (ad, change), item in unique(Path(path)).items():
            caption = store.ads[ad]["ad_copy"] if ad else ""
            text = (f"Current advert caption: {caption}\nProposed edit: {change}\nStated reason: {item['reason']}")
            answers = decisions.ask(text, {k: noul(q) for k, q in QUESTIONS.items()})
            if answers is None:
                raise SystemExit(f"no reply: {decisions.errors[-1:]}")
            scores.append({"ad": ad, "change": change, **{k: float(answers[k]["noul"]) for k in QUESTIONS}})
        result[name] = {"recommendations": len(scores),
                        **{f"{k}_pct": round(100 * sum(s[k] >= 0.5 for s in scores) / len(scores), 1) for k in QUESTIONS},
                        "doubted": [s for s in scores if s["addresses"] < 0.5]}
        print(name, {k: v for k, v in result[name].items() if k != "doubted"})
    (HERE / "results" / "creative_judge.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n",
                                                          encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
