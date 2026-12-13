"""Request understanding. Two Gemini models read each request on their own, and a third settles disagreements.

The result is an intent, which picks the analysis to run, and the facts stated in the question.
A fact is used only if it appears word for word in the question. The models decide no amounts.
"""

import hashlib
import json
import re
from pathlib import Path

from . import guard, llm, patterns

PROMPT = (Path(__file__).resolve().parent / "prompts" / "interpret.md").read_text(encoding="utf8")
STORE = llm.LIBRARY / "interpretations.json"
READERS = {"a": ["gemini-3.5-flash-lite"], "b": ["gemini-3.1-flash-lite"]}
REFEREE = ["gemini-3.6-flash", "gemini-3-flash-preview", "gemini-3.5-flash-lite"]
BATCH = 12
INTENTS = re.findall(r"^\| ([a-z_]+) \|", PROMPT, re.M)[1:]
S, N = {"type": "STRING"}, {"type": "NUMBER"}
FACTS = {
    "minimum_outcomes": N,
    "reference_delivery": S,
    "peer_brand": S,
    "test_ad": S,
    "required_cue": S,
    "creative_question": S,
    "shared_ads": {"type": "ARRAY", "items": S},
    "test_region": S,
    "per_arm": N,
    "setup_fee": N,
    "shared_caps": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["date", "amount"], "properties": {"date": S, "amount": N}}},
    "unit_values": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["ad", "amount"], "properties": {"ad": S, "amount": N}}},
}
SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "required": ["case_id", "intent", "facts", "reading"],
        "properties": {
            "case_id": S,
            "intent": {"type": "STRING", "enum": INTENTS},
            "reading": S,
            "facts": {"type": "OBJECT", "properties": FACTS},
        },
    },
}


def make_item(plan, analyzed):
    """What the readers see: the question and the signed context, with no results and no amounts to allocate."""
    notes = sorted({guard.quotable(ln.limit["reason"]) for ln in plan.elig if ln.limit and ln.limit["reason"]})
    tests = sorted({f"{r['assignment_method']} Held fixed: {r['held_fixed']}" for _, rows, _ in analyzed for r in rows})
    return {"case_id": plan.req["case_id"], "question": guard.quotable(plan.q), "notes": notes, "tests": tests}


def key_of(item):
    return hashlib.sha256((PROMPT + json.dumps(item, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()[:24]


def norm(s):
    return re.sub(r"[‘’“”'\"]", "'", " ".join(str(s).split())).lower()


def money_in(x, text):
    return any(abs(float(m.replace(",", "")) - float(x)) < 1e-9 for m in re.findall(r"\d[\d,]*(?:\.\d+)?", text))


def grounded(facts, question):
    """Keep only the facts the question states word for word."""
    out, low = {}, norm(question)
    for k, v in (facts or {}).items():
        if v in (None, "", [], 0):
            continue
        if k in ("minimum_outcomes", "per_arm", "setup_fee"):
            ok = money_in(v, question)
        elif k == "shared_ads":
            ok = all(norm(a) in low for a in v)
        elif k == "shared_caps":
            ok = all(norm(c["date"]) in low and money_in(c["amount"], question) for c in v)
        elif k == "unit_values":
            ok = all(norm(c["ad"]) in low and money_in(c["amount"], question) for c in v)
        else:
            v = v.strip()
            v = v[1:-1] if len(v) > 2 and v[0] in "‘“'\"" and v[-1] in "’”'\"" else v  # quotes around the whole value only
            v = v if k == "creative_question" else v.rstrip(".")
            ok = norm(v) in low
        if ok:
            out[k] = v
    return out


NEEDS = {
    "minimum_outcomes": ["minimum_outcomes"],
    "past_reference": ["reference_delivery"],
    "peer_reference": ["reference_delivery", "peer_brand"],
    "launch_review": ["test_ad"],
    "placement_cue": ["required_cue", "creative_question"],
    "draft_question": ["creative_question"],
    "shared_cap": ["shared_ads", "shared_caps", "creative_question"],
    "signed_unit_value": ["unit_values"],
}


class Interpreter:
    def __init__(self, client, fresh=False):
        self.c, self.saved = client, {} if fresh else llm.load(STORE, {})

    def _pass(self, todo, models, name, run, extra=None):
        """One model reads every item that has no reading under this name."""
        todo = [i for i in todo if name not in self.saved.get(key_of(i), {})]
        for b in range(0, len(todo), BATCH):
            part = todo[b : b + BATCH]
            data = [{**i, **(extra(i) if extra else {})} for i in part]
            got, model, no = self.c.ask(
                "interpret", run, models, PROMPT, [{"text": json.dumps(data, ensure_ascii=False)}], SCHEMA, len(part), "low"
            )
            by = {g.get("case_id"): g for g in got}
            for i in part:
                g = by.get(i["case_id"])
                if g and g.get("intent") in INTENTS:
                    self.saved.setdefault(key_of(i), {"case_id": i["case_id"]})[name] = {
                        "intent": g["intent"],
                        "facts": grounded(g.get("facts"), i["question"]),
                        "reading": g.get("reading", ""),
                        "model": model,
                        "call": no,
                    }
            llm.dump(STORE, self.saved)
            self.c.log(f"  interpret {name}: {min(b + BATCH, len(todo))}/{len(todo)}")

    def run(self, items, run):
        try:
            for _ in range(2):  # the second round only covers cases missing from a reply
                for name, models in READERS.items():
                    self._pass(items, models, name, run)
            split = [i for i in items if self.disagree(i)]
            self.c.log(f"  interpret: readers disagree on {len(split)} of {len(items)}")
            self._pass(
                split, REFEREE, "referee", run, lambda i: {"two_readers_said": [self.saved[key_of(i)][k]["intent"] for k in ("a", "b")]}
            )
        except llm.Unavailable as e:
            self.c.log(f"  {e}")
        return {i["case_id"]: self.decide(i) for i in items}

    def disagree(self, i):
        s = self.saved.get(key_of(i), {})
        return "a" in s and "b" in s and s["a"]["intent"] != s["b"]["intent"]

    def decide(self, i):
        """The agreed or refereed intent, then the other readings in order, plus the merged facts."""
        s = self.saved.get(key_of(i), {})
        votes = {k: s[k] for k in ("referee", "a", "b") if k in s}
        if not votes:
            return None
        order = []
        for v in votes.values():
            if v["intent"] not in order:
                order.append(v["intent"])
        must, enforced = patterns.signed_conditions(i), None
        if must:
            enforced = must[0] if order[0] != must[0] else None
            order = must + [o for o in order if o not in must]
        facts = {}
        for v in reversed(list(votes.values())):
            facts.update(v["facts"])
        # a needed fact that every reader left out is read by pattern, and the trace says so
        offline = patterns.read(i)
        spare = offline["facts"]
        filled = [k for k in NEEDS.get(order[0], []) if k not in facts and k in spare]
        facts.update({k: spare[k] for k in filled})
        # if none of the readings can run, the pattern reader's choice is tried before the general analysis
        last = offline["intents"][-1]
        if last not in order:
            order.append(last)
        if order[0] != "general" and "general" in order:  # a fallback, so it waits behind every specific reading
            order.remove("general")
            order.append("general")
        for o in order[1:]:  # the next analyses in line need their facts too
            facts.update({k: spare[k] for k in NEEDS.get(o, []) if k not in facts and k in spare})
        first = next(iter(votes.values()))
        return {
            "intents": order,
            "facts": facts,
            "filled": filled,
            "enforced": enforced,
            "reading": first["reading"],
            "votes": {v["model"] + (" (referee)" if k == "referee" else ""): v["intent"] for k, v in votes.items()},
        }
