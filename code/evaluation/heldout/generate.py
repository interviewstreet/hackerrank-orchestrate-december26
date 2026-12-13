"""Generate held-out constraint wording with a model that never sees the parser.

Each item is one sentence a client might add to a budget request, labelled by the category asked for.
The output file is frozen with a hash before the integrity engine is written; do not edit it afterwards.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from agent.llm import LLM  # noqa: E402

# Meaning only, in neutral words: none of the request corpus's phrasing is shown to the model.
SUPPORTED = {
    "min_outcomes": "an ad needs 5 or more verified results before any money goes to it",
    "shared_cap": "ad_101 and ad_102 together may receive 400 dollars at most",
    "single_block": "buy no more than one whole fixed-price package; packages cannot be split",
    "per_market_cap": "in each market that gets money the uninstall percentage must stay at 4 percent or lower",
    "zero_safety": "fund only if the live-mode routing errors number exactly zero",
    "test_only_if_zero": "propose a new test of ad_101 only when its final result count is nil",
    "test_floor": "a test needs a minimum of 120 dollars of media in each arm",
    "top_crop": "only the upper 70 percent of the picture may be shown",
    "secondary_limit": "the cancellation percentage must not go above 6 percent",
    "budget": "the money available is 500 dollars",
}
UNSUPPORTED = [
    "exclude one named market from funding", "a minimum spend for every funded ad", "a maximum share of budget for one ad",
    "split the money evenly", "hold back part of the budget as reserve", "no spend on weekends",
    "only ads published in the last 30 days", "a maximum cost per result", "a limit on a different quality metric",
    "a frequency limit per person", "at least two different ads funded", "never fund a named competitor lookalike",
    "a condition that depends on a later approval by a manager", "round every allocation to multiples of 25 dollars",
    "stop spending on an ad already shown twice this month", "a minimum age of the audience",
]
CONTEXT = "a background remark that changes nothing about which ads may be funded or how much"


def main() -> None:
    llm = LLM()
    prompt = (
        "Write test sentences for a system that reads advertising budget requests. Return JSON "
        '{"items":[{"category":str,"key":str,"text":str}]}. Each text is one natural business sentence in English.\n'
        "1) category 'supported': for every key below write 4 different wordings (varied, casual to formal, no two "
        "with the same structure), keeping the numbers and ad ids exactly:\n"
        + "\n".join(f"- {k}: {v}" for k, v in SUPPORTED.items())
        + "\n2) category 'unsupported': for every requirement below write 2 sentences; key is the requirement:\n"
        + "\n".join(f"- {u}" for u in UNSUPPORTED)
        + f"\n3) category 'context': 30 sentences, each {CONTEXT}; key 'context'. Include some that mention numbers, "
          "dates, markets or products."
    )
    result, meta = llm.json("heldout", [{"text": prompt}], max_tokens=16000)
    items = [{"id": f"h{n:03d}", **item} for n, item in enumerate(result["items"])]
    text = "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items)
    (HERE / "wording.jsonl").write_text(text, encoding="utf-8", newline="\n")
    manifest = {"model": meta["model"], "items": len(items), "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "cost_usd_list": meta.get("cost_usd"), "generated_at": meta.get("at")}
    (HERE / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    print(manifest)


if __name__ == "__main__":
    main()
