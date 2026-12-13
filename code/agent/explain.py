"""The wording step: Gemini picks which checked sentences the client needs.

The rules engine writes a full explanation. It answers everything but often runs to 90 words or more.
Gemini reads the question and returns sentence numbers. Code keeps the decision, its result and the money left open,
restores any guarded sentence the model dropped (why an ad is out, what a test showed) and any sentence a chosen one
depends on, and joins them in the original order.

The model returns numbers, never wording. It cannot change a figure, an ad, an amount or a limit result,
and text planted in the question or the data has nothing to act on. An earlier version let the model reword the draft.
It sometimes blended two facts into a false one, which number checks did not catch.

Choices are saved in library/explanations.json under a hash of the prompt, question and sentences,
so a rerun gives the same output.csv without a key or network.
"""

import hashlib
import json
import re
from pathlib import Path

from . import guard, llm

HERE = Path(__file__).resolve().parent
PROMPT = (HERE / "prompts" / "select_sentences.md").read_text(encoding="utf8")
STORE = llm.LIBRARY / "explanations.json"
MODELS = ("gemini-3.8-flash", "gemini-3.5-flash-lite")  # the second is used only when the first is out of quota or down
BATCH = 20
SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "required": ["case_id", "keep"],
        "properties": {"case_id": {"type": "STRING"}, "keep": {"type": "ARRAY", "items": {"type": "INTEGER"}}},
    },
}
LEANS = re.compile(
    r"(It|Its|Both|All|That|They|Their|This|These|Only|At \$|Run it|Rerun it|Repeat it|Review|Hold|The result covers|No rerun|No review date)\b"
)
RESULT = re.compile(r"\bproduced \d|\breturned \$[\d,.]+ net|\bprojects \d|, or \$[\d.]+ per dollar")

# Sentences the model may not drop: why an ad is ruled out, what a test showed,
# the sums behind each booking option, whether a test can be booked, what must be confirmed or left out,
# and direct answers to a benchmark question.
GUARD = re.compile(
    r"does not meet the requirement|\bis out because\b|\bis cheaper at\b|\bbought \d+% (more|fewer)\b|can be (pooled|credited)|^No usable benchmark"
    r"|^Use the earlier report only|takes no money|^Run it later|^Run one follow-up|\bmisses the [\d.]+% |\bprojects \d|^At \$|^It produced \d|not approved, so its cheaper"
    r"|^(Do not book|Book) |^The test needs \$|^It would start |^Have the client confirm|^Do not borrow|cannot run here"
)


def split(text):
    """Sentences of a draft. Quoted copy stays whole, and a signed note stays with everything it says."""
    out, buf, depth = [], "", 0
    for i, c in enumerate(text):
        buf += c
        depth = depth + 1 if c == "“" else max(0, depth - 1) if c == "”" else depth
        nxt = text[i + 1 : i + 3]
        if (
            depth == 0
            and len(nxt) == 2
            and nxt[0] == " "
            and (nxt[1].isupper() or nxt[1] in "“$0123456789")
            and (c in ".!?" or (c == "”" and text[i - 1] in ".!?"))
        ):
            out.append(buf.strip())
            buf = ""
    out.append(buf.strip())
    merged = []
    for s in out:
        if merged and "in force requires:" in merged[-1] and not re.match(r"Ad_\d|Put |Spend |No ", s):
            merged[-1] += " " + s
        elif s:
            merged.append(s)
    return merged


def leans_on(sents, i):
    """The sentence that has to stay for sentence i to make sense, or None."""
    if i and re.search(r"\bmeets it\b|\bthe requirement\b", sents[i]):
        return next((j for j in range(i - 1, -1, -1) if "in force requires:" in sents[j]), i - 1)
    return i - 1 if i and LEANS.match(sents[i]) else None


def make_item(plan, draft):
    sents, funded = split(draft), {ln.ad_id for ln, a in plan.alloc if a}
    always = {0} if funded else set(range(min(2, len(sents))))  # with nothing funded, the reason stays too
    for i, s in enumerate(sents):
        ads = {a.lower() for a in re.findall(r"[Aa]d_\d+", s)}
        spends = any(f"${a:,.2f}".replace(".00", "") in s and ln.ad_id in ads for ln, a in plan.alloc if a)
        if (
            spends
            or (funded and RESULT.search(s) and (ads & funded or not ads))
            or re.match(r"(Both|All) are (under|at|over|above)|The (other|remaining) \$\S+ stays open", s)
        ):
            always.add(i)
    return {
        "case_id": plan.req["case_id"],
        "question": guard.quotable(plan.req["question"]),
        "sentences": sents,
        "always": sorted(always),
        "guard": [i for i, s in enumerate(sents) if GUARD.search(s) and i not in always],
    }


def assemble(item, keep):
    """Join the kept sentences in their original order, with everything they lean on."""
    sents, want = item["sentences"], set(item["always"]) | set(item["guard"])
    for i in keep:
        want.add(i)
    for i in sorted(want, reverse=True):
        j = leans_on(sents, i)
        while j is not None:
            want.add(j)
            j = leans_on(sents, j)
    # the counts behind a funded ad's rate are in decision_metrics_json
    text = " ".join(re.sub(r"(rate|share) \(\d+ of \d+\)", r"\1", sents[i]) if i in item["always"] else sents[i] for i in sorted(want))
    return re.sub(r"\ba (?=8[\d.]*%|1[18](?:\.\d+)?%)", "an ", text)


def shown(item):
    return {
        "case_id": item["case_id"],
        "question": item["question"],
        "sentences": [{"n": i, "text": s, **({"always": True} if i in item["always"] else {})} for i, s in enumerate(item["sentences"])],
    }


def key_of(item):
    return hashlib.sha256((PROMPT + json.dumps(shown(item), ensure_ascii=False, sort_keys=True)).encode()).hexdigest()[:24]


class Explainer:
    def __init__(self, client, fresh=False):
        self.c, self.saved = client, {} if fresh else llm.load(STORE, {})

    def run(self, items, run):
        """Fill the store for every item that is not in it yet. Returns {case_id: record}."""
        todo = [i for i in items if key_of(i) not in self.saved]
        try:
            for n_try in (1, 2):
                again = []
                for b in range(0, len(todo), BATCH):
                    part = todo[b : b + BATCH]
                    got, model, no = self.c.ask(
                        "explain",
                        run,
                        MODELS,
                        PROMPT,
                        [{"text": json.dumps([shown(i) for i in part], ensure_ascii=False)}],
                        SCHEMA,
                        len(part),
                        "low",
                    )
                    by = {g.get("case_id"): g.get("keep") for g in got}
                    for i in part:
                        keep = by.get(i["case_id"])
                        if isinstance(keep, list) and all(isinstance(k, int) and 0 <= k < len(i["sentences"]) for k in keep):
                            self.saved[key_of(i)] = {
                                "case_id": i["case_id"],
                                "source": model,
                                "call": no,
                                "attempt": n_try,
                                "keep": sorted(set(keep) - set(i["always"])),
                            }
                        else:
                            again.append(i)
                    llm.dump(STORE, self.saved)
                    self.c.log(f"  explain: {min(b + BATCH, len(todo))}/{len(todo)}")
                todo = again
        except llm.Unavailable as e:
            self.c.log(f"  {e}. Explanations without a saved choice keep every sentence")
        out = {}
        for i in items:
            s = self.saved.get(key_of(i))
            out[i["case_id"]] = (
                {**s, "restored": sorted(set(i["guard"]) - set(s["keep"])), "rationale": assemble(i, s["keep"])}
                if s
                else {"source": "rules", "reason": "no valid choice saved, every sentence kept"}
            )
        return out
