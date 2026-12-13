"""Small made-up records, so a test fails for one reason only."""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def line(ad="ad_1", sid="s1", per_dollar=0.1, ok=True, eligible=1, cap=None, scope_cap=None, outcomes=10, rate=5.0, op="<="):
    """An evidence line with only what the planner reads."""
    return SimpleNamespace(
        ad_id=ad,
        sid=sid,
        per_dollar=per_dollar,
        ok=ok,
        cap=cap,
        outcomes=outcomes,
        rate=rate,
        op=op,
        scope={"eligible": eligible, "max_spend_usd": scope_cap},
    )


def outcome(n, day, count, event="order", definition=""):
    return {"report_id": f"outcome-report_{n}", "reported_on": day, "count": count, "event": event, "measurement_definition": definition}


def item(question="How should we split the budget?", notes=(), tests=()):
    return {"case_id": "case_x", "question": question, "notes": list(notes), "tests": list(tests)}


class Client:
    """Stands in for Gemini. It returns the given replies in order and counts the calls."""

    def __init__(self, *replies):
        self.replies, self.asked, self.log = list(replies), [], lambda *_: None

    def ask(self, stage, run, models, system, parts, schema, n_items, thinking="low"):
        self.asked.append(parts)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r, models[0], len(self.asked)
