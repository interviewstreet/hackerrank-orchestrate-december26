"""A second opinion on every plan. A Gemini model gets the same evidence and picks the ads without seeing the agent's choice.

Code turns its order into amounts under the same caps and compares the two plans. A difference is marked for a person to read.
The model's plan is never used. evaluation/second_opinion_review.md shows why, with both versions we tried.
"""

import hashlib
import json
from pathlib import Path

from . import guard, llm

PROMPT = (Path(__file__).resolve().parent / "prompts" / "review.md").read_text(encoding="utf8")
STORE = llm.LIBRARY / "reviews.json"
MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
BATCH = 10
S = {"type": "STRING"}
SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "required": ["case_id", "checks", "order"],
        "propertyOrdering": ["case_id", "checks", "order"],
        "properties": {
            "case_id": S,
            "order": {"type": "ARRAY", "items": S},
            "checks": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "required": ["option", "why", "use"],
                    "propertyOrdering": ["option", "why", "use"],
                    "properties": {"option": S, "why": S, "use": {"type": "BOOLEAN"}},
                },
            },
        },
    },
}


def options(plan):
    """{option name: evidence line}. The name holds the ad and the placement."""
    out = {}
    for ln in plan.lines:
        name = f"{ln.ad_id}@{ln.sid}"
        out[name if name not in out else f"{name}#{len(out)}"] = ln
    return out


def make_item(plan, trace):
    r, seen = plan.req, {s["ad_id"]: s["seen"] for s in trace if "seen" in s and "ad_id" in s}
    num = lambda x: None if x is None else round(x, 2)
    opts = []
    for name, ln in options(plan).items():
        o = {
            "option": name,
            "eligible": ln.scope["eligible"] == 1,
            "market": ln.scope["region"],
            "spend": num(ln.spend),
            "outcomes": ln.outcomes,
            "outcome_status": ln.primary_status,
            "cost_per_outcome": num(ln.cpo),
            "second_metric_pct": num(ln.rate),
            "second_metric_status": ln.sec_status,
        }
        if ln.net is not None:
            o["net_per_dollar"] = num(ln.per_dollar)
        if ln.limit and ln.limit["reason"]:
            o["note"] = guard.quotable(ln.limit["reason"])
        if ln.ad_id in seen:
            o["creative"] = seen[ln.ad_id]
        opts.append(o)
    return {
        "case_id": r["case_id"],
        "question": guard.quotable(r["question"]),
        "budget": float(r["budget_usd"]),
        "goal": f"{r['objective']} of {r['success_event']}",
        "limit": f"{r['secondary_metric']} {r['secondary_operator']} {r['secondary_limit_pct']}%",
        "options": opts,
    }


def key_of(item):
    return hashlib.sha256((PROMPT + json.dumps(item, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()[:24]


def compare(plan, reply):
    """The trace step: which ads the model would fund, after code has applied the caps to its order."""
    opts, rejected, lines = options(plan), [], []
    for name in dict.fromkeys(reply["order"]):
        ln = opts.get(name)
        if ln is None or ln.scope["eligible"] != 1 or ln.ok is not True or not ln.outcomes:
            rejected.append(name)  # unknown, not eligible, or past the limit: code never funds it
        else:
            lines.append(ln)
    theirs, left, room = {}, plan.budget, {}
    for ln in lines:
        key = f"{ln.ad_id}@{ln.sid}"
        free = room.setdefault(ln.sid, plan.budget if ln.scope["max_spend_usd"] is None else ln.scope["max_spend_usd"])
        usd = min(left, free, plan.budget if ln.cap is None else ln.cap)
        if usd > 0 and key not in theirs:
            theirs[key], left, room[ln.sid] = round(usd, 2), left - usd, free - usd
    ours = {}
    for ln, usd in plan.alloc:
        ours[f"{ln.ad_id}@{ln.sid}"] = round(ours.get(f"{ln.ad_id}@{ln.sid}", 0) + usd, 2)
    verdict = "same plan" if ours == theirs else "same ads, other amounts" if set(ours) == set(theirs) else "other ads"
    return {
        "step": "second_opinion",
        "model": reply["model"],
        "call": reply["call"],
        "verdict": verdict,
        "model_plan": theirs,
        "rejected_by_code": rejected,
        "why": {c["option"]: c["why"] for c in reply["checks"] if c["option"].split("#")[0] in set(ours) ^ set(theirs)},
        "person_should_read": verdict == "other ads",
    }


class Reviewer:
    def __init__(self, client, fresh=False):
        self.c, self.saved = client, {} if fresh else llm.load(STORE, {})

    def run(self, items, run):
        """{case_id: reply}. A case without a reply has no second opinion, and its plan stands."""
        todo = [i for i in items if key_of(i) not in self.saved]
        try:
            for _ in range(2):  # the second round only covers cases missing from a reply
                todo = [i for i in todo if key_of(i) not in self.saved]
                for b in range(0, len(todo), BATCH):
                    part = todo[b : b + BATCH]
                    got, model, no = self.c.ask(
                        "review", run, MODELS, PROMPT, [{"text": json.dumps(part, ensure_ascii=False)}], SCHEMA, len(part), "medium"
                    )
                    by = {g.get("case_id"): g for g in got}
                    for i in part:
                        g = by.get(i["case_id"])
                        if g and isinstance(g.get("order"), list):
                            self.saved[key_of(i)] = {
                                "case_id": i["case_id"],
                                "order": g["order"],
                                "checks": g.get("checks", []),
                                "model": model,
                                "call": no,
                            }
                    llm.dump(STORE, self.saved)
                    self.c.log(f"  review: {min(b + BATCH, len(todo))}/{len(todo)}")
        except llm.Unavailable as e:
            self.c.log(f"  {e}")
        return {i["case_id"]: self.saved[key_of(i)] for i in items if key_of(i) in self.saved}
