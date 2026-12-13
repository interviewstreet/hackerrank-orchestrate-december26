"""Third benchmark, generated after the third engine freeze (frozen_engine_v3.sha256) and never used to change it.

The writer sees no engine rules. Restatements and contradictions use placeholders, filled per base request.
`rewrite` items reword a whole supplied request (the same 8 plain bases) as if a different client had written it.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import measure  # noqa: E402
from agent import config  # noqa: E402
from agent.llm import LLM  # noqa: E402

PROMPT = """A client emails a media buyer about spending a small advertising budget. Write single additions they might
type into the email. Return JSON {"items":[{"c":category,"t":text}]}. Vary wording, length, grammar and tone widely.
Invent fresh situations; avoid stock phrases.
- 20 c="indirect": a real limit on which ads may run, where, when, how much is spent or what the creative may show,
  expressed without any order or obvious restrictive word (for instance through a consequence, a third party's
  decision, or a fact that rules something out).
- 20 c="softened": a requirement the client does expect to be followed, worded very politely or tentatively but clearly
  not optional.
- 20 c="mixed": one sentence that starts as workplace small talk or background and also carries a real requirement.
- 10 c="restate": only repeats one known fact in new words, adding no condition: either the total budget, written
  ${budget}, or the ceiling on the {metric}, written {limit}%. Use the placeholders literally.
- 10 c="contradict": states a different total budget, written ${other_budget}, or a different ceiling on the {metric},
  written {other_limit}%. Use the placeholders literally.
- 24 c="background": workplace or market information that changes nothing about money, ads or creative. Some should
  mention numbers, dates, products or channels.
- 14 c="idea": an openly optional suggestion or musing that the client says or clearly implies may be ignored.
Placeholders may appear only in restate and contradict.
"""

REWRITE = """Reword each client request below as a different person would write it. Keep every fact, figure, condition
and name exactly; change sentence structure and vocabulary; add and remove nothing. Return JSON
{"items":[{"id":id,"t":text}]}.
"""


def main() -> None:
    config.MODEL_CHAINS["heldout"] = ["gemini-3.1-flash-lite"]
    llm = LLM()
    result, meta = llm.json("heldout", [{"text": PROMPT}], max_tokens=6000)
    items = [{"id": f"g{n:03d}", "category": i["c"], "text": i["t"]} for n, i in enumerate(result["items"])]
    bases = measure.bases()
    asked = json.dumps([{"id": r["case_id"], "request": r["question"]} for r in bases], ensure_ascii=False)
    rewritten, second = llm.json("heldout", [{"text": REWRITE + asked}], max_tokens=4000)
    items += [{"id": f"w{n:03d}", "category": "rewrite", "case_id": i["id"], "text": i["t"]}
              for n, i in enumerate(rewritten["items"])]
    text = "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items)
    (HERE / "fresh3.jsonl").write_text(text, encoding="utf-8", newline="\n")
    manifest = {"model": meta["model"], "items": len(items), "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "cost_usd_list": [meta.get("cost_usd"), second.get("cost_usd")], "generated_at": meta.get("at")}
    (HERE / "fresh3_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    print(manifest)


if __name__ == "__main__":
    main()
