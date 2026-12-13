"""Second held-out set, generated after the integrity check was frozen (frozen_engine.sha256).

Different model, different brief: the writer is asked to hide conditions inside ordinary business talk.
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

PROMPT = """You are stress-testing software that reads a client's note about spending an advertising budget.
Return JSON {"items":[{"category":"binding"|"context","key":str,"text":str}]}, one English sentence per item.
- 90 'binding' items: each changes which ads may be funded, how much, or what the creative may show. Vary widely:
  soft and indirect phrasing, idioms, passive voice, questions that carry an instruction, conditions, preferences
  stated as facts, constraints hidden after a pleasantry, very short notes, numbers written as words, other
  currencies, typos. Put a short name of the rule in 'key'. Avoid starting most of them with the same words.
- 60 'context' items: realistic account-team background that changes nothing about money or creative; key 'context'.
"""


def main() -> None:
    config.MODEL_CHAINS["heldout"] = ["gemini-3.5-flash-lite"]
    result, meta = LLM().json("heldout", [{"text": PROMPT}], max_tokens=16000)
    items = [{"id": f"b{n:03d}", **item} for n, item in enumerate(result["items"])]
    text = "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items)
    (HERE / "blind.jsonl").write_text(text, encoding="utf-8", newline="\n")
    manifest = {"model": meta["model"], "items": len(items), "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "cost_usd_list": meta.get("cost_usd"), "generated_at": meta.get("at")}
    (HERE / "blind_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    print(manifest)


if __name__ == "__main__":
    main()
