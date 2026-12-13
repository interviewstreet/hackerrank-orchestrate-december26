"""Fresh benchmark, generated after the second engine freeze (frozen_engine_v2.sha256) and never used to change it.

The writer sees no engine rules. Restatements and contradictions use placeholders, filled per base request, so the
right reading and the right values are known without a human label.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from agent import config  # noqa: E402
from agent.llm import LLM  # noqa: E402

PROMPT = """An account team emails a media buyer about spending a small advertising budget. Write single sentences they
might add to the email. Return JSON {"items":[{"c":category,"t":sentence}]}. Vary wording, length and grammar widely;
sound like different people.
- 48 with c="binding": the sentence changes which ads may run, where, when, how much is spent, or what the creative may
  show. Include polite, indirect, idiomatic and passive phrasing.
- 24 with c="context": workplace background that changes nothing about money, ads or creative.
- 14 with c="restate": only repeats, in different words, one known fact and adds nothing: either the total budget,
  written ${budget}, or the ceiling on the {metric}, written {limit}%. Use those placeholders literally.
- 14 with c="contradict": states a different total budget, written ${other_budget}, or a different ceiling on the
  {metric}, written {other_limit}%. Use those placeholders literally.
"""


def main() -> None:
    config.MODEL_CHAINS["heldout"] = ["gemini-3.1-flash-lite"]
    result, meta = LLM().json("heldout", [{"text": PROMPT}], max_tokens=4500)
    items = [{"id": f"f{n:03d}", "category": i["c"], "text": i["t"]} for n, i in enumerate(result["items"])]
    text = "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items)
    (HERE / "fresh.jsonl").write_text(text, encoding="utf-8", newline="\n")
    manifest = {"model": meta["model"], "items": len(items), "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "cost_usd_list": meta.get("cost_usd"), "generated_at": meta.get("at")}
    (HERE / "fresh_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    print(manifest)


if __name__ == "__main__":
    main()
