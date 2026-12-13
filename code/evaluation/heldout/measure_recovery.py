"""Score the Decision 1 second reader on the held-out sentences and on the corpus's unexplained sentences."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from agent import integrity, recovery  # noqa: E402
from agent.data import read_requests  # noqa: E402
from agent.decide import Decisions  # noqa: E402
from measure import bases  # noqa: E402


def main() -> None:
    decisions = Decisions()
    result: dict = {"threshold": recovery.THRESHOLD}
    base = bases()[0]
    for name in ("wording.jsonl", "blind.jsonl"):
        items = [json.loads(x) for x in (HERE / name).read_text(encoding="utf-8").splitlines() if x]
        scores = recovery.judge(decisions, [i["text"] for i in items])
        if scores is None:
            raise SystemExit(f"no reply: {decisions.errors}")
        rows = list(zip(items, scores))
        binding = [(i, s) for i, s in rows if i["category"] != "context" and i["key"] not in ("budget", "secondary_limit")]
        context = [s for i, s in rows if i["category"] == "context"]
        passed = [(i, s) for i, s in binding
                  if integrity.assess({**base, "question": f"{base['question']} {i['text']}"}).ok]
        result[name] = {
            "binding": len(binding), "model_alone_detects": sum(s >= recovery.THRESHOLD for _, s in binding),
            "context": len(context), "model_alone_false_alarms": sum(s >= recovery.THRESHOLD for s in context),
            "passed_by_rules": len(passed), "of_those_caught_by_model": sum(s >= recovery.THRESHOLD for _, s in passed),
            "still_missed_by_both": [i["text"] for i, s in passed if s < recovery.THRESHOLD],
        }
    loose: dict[str, int] = {}
    affected = []
    for name in ("marketing_requests.csv", "sample_marketing_requests.csv"):
        for row in read_requests(name):
            found = [r["text"] for r in integrity.assess(row).recognized if r["role"] == "context"]
            affected.append(found)
            loose.update(dict.fromkeys(found, 0))
    texts = list(loose)
    scores = recovery.judge(decisions, texts)
    if scores is None:
        raise SystemExit(f"no reply: {decisions.errors}")
    flagged = {t for t, s in zip(texts, scores) if s >= recovery.THRESHOLD}
    result["corpus"] = {"unexplained_sentences": len(texts), "flagged": len(flagged),
                        "requests_that_would_stop": sum(bool(flagged & set(f)) for f in affected),
                        "requests": len(affected), "flagged_text": sorted(flagged)}
    result["recorded_cost_usd_all_calls"] = round(decisions.spent(), 4)
    text = json.dumps(result, indent=1, ensure_ascii=False)
    (HERE / "recovery_results.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
