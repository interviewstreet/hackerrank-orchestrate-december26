"""Requests from campaigns whose wording was not read while the compiler was written.

    python code/evaluation/heldout/cross_validate.py

The campaigns are split 20 / 10 by a hash of their ID. The compiler was written from the 20; the 10 were first run
after that (first look: 7 of 166 stopped, unseen_campaigns_first_look.txt). Stops found then were fixed, so the current
figure for the 10 is a regression check, not an estimate. The enforced rules in grammar.py and textrules.py were
written earlier from all 500 requests.
"""
from __future__ import annotations

import collections
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from agent import integrity  # noqa: E402
from agent.data import read_requests  # noqa: E402


def split() -> tuple[list[dict], list[dict]]:
    requests = read_requests()
    order = sorted({r["campaign_id"] for r in requests}, key=lambda c: hashlib.sha256(c.encode()).hexdigest())
    development = set(order[:20])
    return ([r for r in requests if r["campaign_id"] in development],
            [r for r in requests if r["campaign_id"] not in development])


def main() -> None:
    result = {}
    groups = dict(zip(("development campaigns", "held-out campaigns"), split()))
    groups["sample requests"] = read_requests("sample_marketing_requests.csv")
    for name, rows in groups.items():
        reports = [integrity.assess(r) for r in rows]
        result[name] = {"requests": len(rows), "stopped": sum(not r.ok for r in reports),
                        "reasons": dict(collections.Counter(i.code for r in reports for i in r.issues))}
    (HERE / "cross_validation.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
