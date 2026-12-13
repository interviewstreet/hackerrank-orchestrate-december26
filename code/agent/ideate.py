"""Creative ideas. Gemini reads the request, looks at the ad and writes the one change to test, the idea to borrow or the new brief.

Code decides when an idea is needed, prices the test and keeps everything else fixed. The model
writes three options for each case. Code drops the ones with invented offers, figures, wrong language or repeated copy. A second
model then picks the strongest option that is left, or sends them all back with a reason. A case gets six tries, the later ones
with stronger models. If none passes both, a plain idea built only from the ad's own words stands in. Saved ideas
go through the code checks again on every run, so a stricter check also applies to them.
"""

import hashlib
import json
import re
from pathlib import Path

from . import creative as C, guard, llm
from .text import language
from .vision import media_parts

PROMPT = (Path(__file__).resolve().parent / "prompts" / "ideate.md").read_text(encoding="utf8")
CRITIC = (Path(__file__).resolve().parent / "prompts" / "critique.md").read_text(encoding="utf8")
STORE = llm.LIBRARY / "ideas.json"
MODELS = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]  # the next one is used when a model is out of quota
STRONG = ["gemini-3.6-flash", "gemini-3-flash-preview"]  # few free calls a day, so they take only the cases the first rounds leave
CRITICS = ["gemini-3.1-flash-lite"]
BATCH, TRIES = 8, 6
COPY, VISUAL = "first line of copy", {"video": ["opening scene", "on-screen text"], "image": ["image scene", "image crop", "on-image text"]}
S = {"type": "STRING"}
FIELDS = ("asked", "element", "line", "change", "why", "detail", "source_ad", "headline", "avoid")
OPTION = {
    "type": "OBJECT",
    "required": ["asked", "element", "line", "change", "why"],
    "propertyOrdering": [*FIELDS, "scene"],
    "properties": {"scene": {"type": "INTEGER"}, **{f: S for f in FIELDS}},
}
SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "required": ["case_id", "options"],
        "propertyOrdering": ["case_id", "options"],
        "properties": {"case_id": S, "options": {"type": "ARRAY", "items": OPTION}},
    },
}
VERDICTS = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "required": ["case_id", "best", "problem"],
        "properties": {"case_id": S, "best": {"type": "INTEGER"}, "problem": S},
    },
}
OFFER = re.compile(
    r"\b(free|guarantee\w*|discount\w*|sale|savings?|save|off|win|prize\w*|cheap\w*|best|fast\w*|instant\w*|exclusive\w*|secure\w*|without|never|always|only|every\w+|quick\w*|hurry|ready|on time|sells? out|selling out|bundle\w*|reserve\w*)\b",
    re.I,
)


def scenes(store, ad):
    """Timeline rows from the client's own videos that use this ad's kind of asset, as [(ad_id, row)]."""
    out, seen = [], set()
    for a in sorted(store.ads.values(), key=lambda a: (a["ad_id"] != ad["ad_id"], int(a["ad_id"].split("_")[1]))):
        f = C.facts(a)
        if a["campaign_id"] == ad["campaign_id"] and a["ad_source"] != "peer" and f and f["kind"] == "video" and C.media_key(a) not in seen:
            seen.add(C.media_key(a))
            out += [(a["ad_id"], r) for r in f["timeline"]]
    return out


def make_item(plan, mode, ad, aim=None, peers=(), market=None):
    r, brief = plan.req, plan.tools.s.briefs[plan.req["campaign_id"]]["text"]
    f = C.facts(ad)
    item = {
        "case_id": r["case_id"],
        "mode": mode,
        "question": guard.quotable(r["question"]),
        "brief": brief.split("## Budget")[0].strip(),
        "goal": plan.evn,
        "limit": f"{plan.mx} {plan.op} {plan.lim:g}%",
        "ad": {
            "ad_id": ad["ad_id"],
            "brand": ad["brand"],
            "copy": guard.quotable(ad["ad_copy"] or ""),
            "button": ad["cta"] or "",
            "shows": C.describe(ad) if f else "text only",
        },
        "write_in": language(ad["ad_copy"] or ""),
    }
    if market:
        item["market"] = market
    if aim:
        item["aim"] = aim
    if mode in ("test", "peer"):
        item["elements_allowed"] = [COPY] + (VISUAL[f["kind"]] if f else [])
    if mode == "test":
        item["scenes"] = (
            [
                {"scene": i, "ad_id": a, "from": C.clock(x["start_ms"]), "to": C.clock(x["end_ms"]), "shows": x["shows"]}
                for i, (a, x) in enumerate(scenes(plan.tools.s, ad))
            ]
            if f and f["kind"] == "video"
            else []
        )
    if peers:
        item["peer_ads"] = [
            {"ad_id": a["ad_id"], "brand": a["brand"], "copy": guard.quotable(a["ad_copy"] or ""), "button": a["cta"] or ""} for a in peers
        ]
    return item


def key_of(item):
    return hashlib.sha256((PROMPT + json.dumps(item, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()[:24]


def plain(t):
    return re.sub(r"[^\w]+", " ", t.lower()).strip()


def content(t):
    return {w for w in plain(t).split() if len(w) >= 4} - {
        "should",
        "would",
        "could",
        "does",
        "with",
        "your",
        "this",
        "that",
        "they",
        "them",
        "when",
        "their",
    }


def design_question(text):
    """The question a client asks about the ad itself, such as "Should availability lead the ad?". Planning questions ("Can we ...") are left out."""
    for q in re.findall(r"(?:^|[.?!:]\s+|[‘“])((?:should|would|can|could|does|when) [^.?!]*\?)", text, re.I):
        if not re.search(r"\b(we|team|budget)\b", q, re.I):
            return q
    return None


def problem(item, g):
    """Why a reply cannot be used, or None."""
    line, change, why, ad = (g.get("line") or "").strip(), (g.get("change") or "").strip(), (g.get("why") or "").strip(), item["ad"]
    element = g.get("element")
    ask = design_question(item["question"]) if item["mode"] in ("copy", "test") else None
    if ask and len(content(ask) & content(g.get("asked") or "")) < 2:
        return f"the client asks “{ask}” and the idea must do that"
    if (
        not why
        or len(why.split()) > 30
        or element not in {"copy": [COPY], "brief": ["new still image"]}.get(item["mode"], item.get("elements_allowed"))
    ):
        return "missing reason, or an element that is not allowed"
    if element == COPY or item["mode"] == "brief":
        if not 3 <= len(line.split()) <= 20:
            return "line is missing or longer than 16 words"
        if language(line) != language(ad["copy"] or line):
            return "line is in the wrong language"
        if plain(line) in plain(" ".join([ad["copy"]] + [p["copy"] for p in item.get("peer_ads", [])])):
            return "line is already in an ad, write new words"
    if element != COPY and (not 4 <= len(change.split()) <= 45 or re.search(r"\bscene \d", change)):
        return "change is missing, too long or names a shot by number"
    new = " ".join([line, change, g.get("headline") or ""])
    known = " ".join(
        [ad["copy"], ad["shows"], item["brief"], item["question"], item.get("aim", ""), item["limit"], item["goal"]]
        + [s["shows"] for s in item.get("scenes", [])]
    )
    extra = {n for n in re.findall(r"\d[\d.,]*", new)} - set(re.findall(r"\d[\d.,]*", known + " " + ad["ad_id"]))
    if extra:
        return "figure that is not in the client's material: " + ", ".join(sorted(extra))
    bad = {w.lower() for w in OFFER.findall(line + " " + (g.get("headline") or ""))} - {w.lower() for w in OFFER.findall(known)}
    if bad:
        return "offer or promise that is not in the client's material: " + ", ".join(sorted(bad))
    borrowed = content(" ".join(p["copy"] for p in item.get("peer_ads", []) if p["brand"] != ad["brand"])) - content(known)
    claims = content(line + " " + (g.get("headline") or "")) & borrowed
    if len(claims) > 1:
        return "the line carries over the other brand's claim: " + ", ".join(sorted(claims))
    rivals = [p["brand"] for p in item.get("peer_ads", []) if p["brand"] != ad["brand"]]
    if any(r.lower() in new.lower() for r in rivals):
        return "the client's ad would name another brand"
    if guard.hostile(" ".join(str(g.get(k) or "") for k in FIELDS)):
        return "instruction text"
    if item["mode"] in ("peer", "brief"):
        ids = {p["ad_id"] for p in item["peer_ads"] if p["brand"] != ad["brand"]}
        if g.get("source_ad") not in ids or not (g.get("detail") or "").strip():
            return "no source ad or detail"
    if item["mode"] == "brief" and not (g.get("headline") and g.get("avoid")):
        return "brief is incomplete"
    return None


def stand_in(item):
    """An idea made only from words already in the ads, for runs without a model."""
    own, button = item["ad"], item["ad"]["button"] or "continue"
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", own["copy"]) if len(s.split()) > 2]
    g = {
        "element": COPY,
        "line": parts[-1] if len(parts) > 1 else f"Check that this fits you before you choose {button}.",
        "change": "",
        "scene": -1,
        "critic": "not read",
        "moved": len(parts) > 1,
        "why": "It puts the step closest to the result first, which may bring in better-matched people.",
        "by": "stand-in",
    }
    if item["mode"] in ("peer", "brief"):
        peer = next(p for p in item["peer_ads"] if p["brand"] != own["brand"])
        said = re.split(r"(?<=[.!?])\s+", peer["copy"])[0]
        g.update(
            element="new still image" if item["mode"] == "brief" else COPY,
            source_ad=peer["ad_id"],
            detail=f"the opening words “{said}”",
            headline=own["brand"],
            avoid="the other brand’s offer and claims",
            change="Open with one message as short and direct, using only the client’s own facts.",
        )
    return g


def first_line_change(g):
    return (
        f"Move “{g['line']}” to the front and leave the rest as it is."
        if g.get("moved")
        else f"Add “{g['line']}” as the first line and leave the rest as it is."
    )


def sentence(g, ad_id, peer=None):
    """The idea as one line for the client. It is added after the other sentences, so choosing those cannot drop it."""
    what = first_line_change(g) if g["element"] == COPY else f"change the {g['element']}. {g['change']}"
    what = what[0].lower() + what[1:]
    detail = re.sub(r"^(The|An?)\b", lambda m: m[0].lower(), g.get("detail", "").rstrip("."))
    return f"Idea to test on {ad_id}: {what.rstrip('.')}." + (f" It is inspired by the {peer} creative: {detail}." if peer else "")


class Ideas:
    def __init__(self, client, dataset, fresh=False):
        self.c, self.root, self.saved = client, Path(dataset), {} if fresh else llm.load(STORE, {})

    def run(self, wanted, run):
        """{key: idea} for [(item, media paths)]. An item without a usable reply is left out."""
        items = {key_of(i): (i, m) for i, m in wanted}
        rec = lambda k: self.saved.setdefault(k, {"case_id": items[k][0]["case_id"], "mode": items[k][0]["mode"]})
        for k in items:
            r = self.saved.get(k, {})
            why = problem(items[k][0], r["idea"]) if "idea" in r else None
            if why:
                r.setdefault("refused", []).append({"by": "code", "why": why, "idea": r["idea"].get("line") or r["idea"].get("change")})
                r.pop("idea")
        try:
            for n_try in range(1, TRIES + 1):
                todo = [
                    k
                    for k in items
                    if "idea" not in self.saved.get(k, {})
                    and "options" not in self.saved.get(k, {})
                    and len(self.saved.get(k, {}).get("refused", [])) < n_try
                ]
                groups = {}
                for k in todo:
                    groups.setdefault(tuple(items[k][1]), []).append(k)
                parts = [g[b : b + BATCH] for g in groups.values() for b in range(0, len(g), BATCH)]
                for n, part in enumerate(parts, 1):
                    shown = [
                        {**items[k][0], **({"your_last_try_was_refused": rec(k)["refused"][-1]} if rec(k).get("refused") else {})}
                        for k in part
                    ]
                    got, model, no = self.c.ask(
                        "ideate",
                        run,
                        MODELS if n_try < 3 else STRONG + MODELS,
                        PROMPT,
                        media_parts(self.root, items[part[0]][1]) + [{"text": json.dumps(shown, ensure_ascii=False)}],
                        SCHEMA,
                        len(part),
                        "medium",
                    )
                    by = {g.get("case_id"): g for g in got}
                    for k in part:
                        g = by.get(items[k][0]["case_id"])
                        opts = [
                            {**{f: o[f].strip() for f in FIELDS if o.get(f)}, "scene": o.get("scene", -1), "by": model, "call": no}
                            for o in (g or {}).get("options", [])
                        ]
                        bad = [problem(items[k][0], o) for o in opts]
                        rec(k)["dropped"] = rec(k).get("dropped", 0) + sum(map(bool, bad))
                        if opts and not all(bad):
                            rec(k)["options"] = [o for o, b in zip(opts, bad) if not b]
                        else:
                            rec(k).setdefault("refused", []).append({"by": "code", "why": "; ".join(dict.fromkeys(bad)) or "no reply"})
                    llm.dump(STORE, self.saved)
                    self.c.log(f"  ideate: {n}/{len(parts)} calls, round {n_try}")
                self.critique([k for k in items if "options" in self.saved.get(k, {})], items, run)
        except llm.Unavailable as e:
            self.c.log(f"  {e}")
        return {k: {**self.saved[k]["idea"], "critic": "passed"} for k in items if "idea" in self.saved.get(k, {})}

    def critique(self, keys, items, run):
        """The second model picks one option for each case or refuses them all. It sees no media, so it judges the words."""
        for b in range(0, len(keys), BATCH):
            part = keys[b : b + BATCH]
            shown = [
                {
                    **{f: v for f, v in items[k][0].items() if f not in ("scenes", "elements_allowed")},
                    "ideas": [{"n": n, **{f: v for f, v in o.items() if f in FIELDS}} for n, o in enumerate(self.saved[k]["options"])],
                }
                for k in part
            ]
            got, model, no = self.c.ask(
                "ideate", run, CRITICS, CRITIC, [{"text": json.dumps(shown, ensure_ascii=False)}], VERDICTS, len(part), "low"
            )
            by = {g.get("case_id"): g for g in got}
            for k in part:
                g = by.get(items[k][0]["case_id"])
                if g is None:
                    continue
                opts = self.saved[k].pop("options")
                if 0 <= g["best"] < len(opts):
                    self.saved[k]["idea"] = {**opts[g["best"]], "chosen_from": len(opts), "critic_model": model, "critic_call": no}
                else:
                    self.saved[k].setdefault("refused", []).append(
                        {"by": model, "why": g["problem"], "idea": " | ".join(o.get("line") or o.get("change") for o in opts)}
                    )
            llm.dump(STORE, self.saved)
