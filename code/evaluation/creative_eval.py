"""Score the creative quality rules against the labelled recommendations of the submitted output."""
from __future__ import annotations

import collections
import json
import sqlite3
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from agent import config, quality  # noqa: E402


def condition_of(case_id: str, ad: str) -> str:
    """Signed condition for the ad, from the trace of the run that produced the labelled output."""
    path = CODE / "traces" / f"{case_id}.json"
    for step in json.loads(path.read_text(encoding="utf-8"))["steps"]:
        if step["step"] == "creative_gate":
            for key, verdict in step["verdicts"].items():
                if key.split("|")[0] == ad and verdict.get("condition"):
                    return verdict["condition"]
    return ""


def main() -> None:
    labelled = json.loads((CODE / "evaluation" / "heldout" / "creative_labels.json").read_text(encoding="utf-8"))
    with sqlite3.connect(f"file:{(config.DATASET / 'ads.sqlite').as_posix()}?mode=ro", uri=True) as db:
        ads = {a: (copy or "", cta or "") for a, copy, cta in db.execute("SELECT ad_id, ad_copy, cta FROM ads")}
    tally, detail = collections.Counter(), []
    for item in labelled:
        ad = item["ad"]
        copy, button = ads.get(ad, ("", ""))
        found = quality.faults(item, copy, button, condition_of(item["case_id"], ad))
        outcome = ("true_positive" if found else "false_negative") if item["defect"] else (
            "false_positive" if found else "true_negative")
        tally[outcome] += 1
        if outcome.startswith("false"):
            detail.append({"outcome": outcome, "ad": ad, "change": item["proposed_change"][:110],
                           "label": item["defect"], "gate": found})
    result = {"recommendations": len(labelled), "labelled_defective": tally["true_positive"] + tally["false_negative"],
              **tally, "disagreements": detail}
    (CODE / "evaluation" / "results" / "creative_quality.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
