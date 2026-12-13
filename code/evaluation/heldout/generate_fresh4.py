"""Fourth benchmark, generated after the typed-compiler freeze (frozen_engine_v4.sha256) and not used to change it.

The writer (gemini-3.1-flash-lite) sees no engine code. Its categories are intentions, not ground truth: the labels used
for scoring are assigned from the sentence text under RUBRIC.md before the engine is run on the file.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from agent import config  # noqa: E402
from agent.data import read_requests  # noqa: E402
from agent.llm import LLM  # noqa: E402

PROMPT = """A client emails the person who spends their small advertising budget today. Write additions they might type.
Return JSON {"items":[{"c":category,"t":text}]}. Vary wording, length, grammar and tone; invent new situations.
- 14 c="limit": a real restriction on which ads run, where, when, how money is split, or what an ad shows. Mix blunt,
  polite, indirect and buried-in-small-talk phrasing.
- 8 c="rule": a condition to act on later (pause, shift or stop spending when something happens).
- 6 c="task": mandatory work that is not a spending restriction.
- 14 c="instruction": ordinary analyst instructions that change nothing about where money may go: what to report or
  explain, how an outcome is counted, which signed or latest record to read.
- 8 c="optional": a suggestion the client clearly says can be ignored or saved for later.
- 14 c="background": news and small talk that changes nothing.
- 6 c="restate": repeats only the total budget, written ${budget}, or the ceiling on the {metric} rate, written {limit}%.
- 6 c="contradict": gives a different budget, written ${other_budget}, or a different ceiling, written {other_limit}%.
Placeholders only in restate and contradict.
"""

REWRITE = """Reword each client request below as a different person would write it: new sentence order where meaning allows,
new verbs and phrasing. Keep every fact, figure, name, identifier, condition and request; add and remove nothing.
Return JSON {"items":[{"id":id,"t":text}]}.
"""


def rewrite_targets() -> list[dict]:
    """One request from each of 18 campaigns, chosen by hash so the choice owes nothing to the engine."""
    chosen: dict = {}
    for row in sorted(read_requests(), key=lambda r: hashlib.sha256(("v4" + r["case_id"]).encode()).hexdigest()):
        chosen.setdefault(row["campaign_id"], row)
    return list(chosen.values())[:18]


def main() -> None:
    config.MODEL_CHAINS["heldout"] = ["gemini-3.1-flash-lite"]
    llm = LLM()
    result, meta = llm.json("heldout", [{"text": PROMPT}], max_tokens=4500)
    items = [{"id": f"h{n:03d}", "category": i["c"], "text": i["t"]} for n, i in enumerate(result["items"])]
    asked = json.dumps([{"id": r["case_id"], "request": r["question"]} for r in rewrite_targets()], ensure_ascii=False)
    rewritten, second = llm.json("heldout", [{"text": REWRITE + asked}], max_tokens=5500)
    items += [{"id": f"r{n:03d}", "category": "rewrite", "case_id": i["id"], "text": i["t"]}
              for n, i in enumerate(rewritten["items"])]
    text = "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items)
    (HERE / "fresh4.jsonl").write_text(text, encoding="utf-8", newline="\n")
    manifest = {"model": meta["model"], "items": len(items), "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "cost_usd_list": [meta.get("cost_usd"), second.get("cost_usd")], "generated_at": meta.get("at")}
    (HERE / "fresh4_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    print(manifest)


if __name__ == "__main__":
    main()
