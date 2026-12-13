"""What the media shows, written by a model that views each file once, and a second reading of every placement requirement.

`Describer` views an image, a gallery or the exact clip that was served. It is not told what the description is for.
`Matcher` judges a requirement from that description, the copy and the button, without seeing the media. It is a second line
next to the models in vision.py that view the media with the requirement in hand, and an ad needs both to run.
`Comparer` sees all the ads of a case side by side when those two leave no ad, or leave two where only one can be meant.
"""

import hashlib
import json
from pathlib import Path

from . import creative as C, guard, llm
from .text import language
from .vision import media_parts

HERE = Path(__file__).resolve().parent
PROMPT, MATCH, COMPARE = ((HERE / "prompts" / f).read_text(encoding="utf8") for f in ("describe.md", "match.md", "compare.md"))
MATCHES, COMPARISONS = llm.LIBRARY / "matches.json", llm.LIBRARY / "comparisons.json"
MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
MATCHERS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
COMPARERS = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3-flash-preview"]
BATCH = 8
S, N, I = {"type": "STRING"}, {"type": "NUMBER"}, {"type": "INTEGER"}
SCHEMA = {
    "type": "OBJECT",
    "required": ["summary", "printed_text", "address", "town", "address_place", "moments"],
    "properties": {
        "summary": S,
        "printed_text": S,
        "address": S,
        "town": S,
        "address_place": S,
        "moments": {
            "type": "ARRAY",
            "items": {"type": "OBJECT", "required": ["start", "end", "shows"], "properties": {"start": N, "end": N, "shows": S}},
        },
    },
}
MATCH_SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "required": ["id", "meets", "moment", "shown"],
        "properties": {"id": S, "meets": {"type": "BOOLEAN"}, "moment": I, "shown": S},
    },
}

COMPARE_SCHEMA = {"type": "OBJECT", "required": ["ads", "why"], "properties": {"ads": {"type": "ARRAY", "items": S}, "why": S}}


def record(reply, video, window):
    """The reply as a stored fact, or None if it cannot be used. Times become milliseconds in the whole video."""
    if not isinstance(reply, dict) or not (reply.get("summary") or "").strip():
        return None
    rows, start = [], window[0] / 1000 if window else 0.0
    length = (window[1] - window[0]) / 1000 if window else None
    for m in reply.get("moments") or []:
        a, b = float(m["start"]), float(m["end"])
        if length and start and min(x["start"] for x in reply["moments"]) >= min(start, length) - 0.1:
            a, b = a - start, b - start  # the model counted from the start of the whole video
        a, b = max(0.0, a), min(b, length) if length else b
        if b - a >= 0.1 and m["shows"].strip():
            rows.append(
                {"start_ms": round((start + a) * 1000), "end_ms": round((start + b) * 1000), "shows": m["shows"].strip().rstrip(".")}
            )
    if video and not rows:
        return None
    out = {"kind": "video" if video else "image", "summary": reply["summary"].strip(), "printed_text": reply["printed_text"].strip()}
    if video:
        out["timeline"] = rows
    if reply.get("address") and reply.get("town"):
        out["printed_address"] = {
            "text": reply["address"].strip(),
            "town": reply["town"].strip().title() if reply["town"].isupper() else reply["town"].strip(),
            "where": reply["address_place"].strip() or "the image",
        }
    return out


class Describer:
    def __init__(self, client, dataset, fresh=False):
        self.c, self.root = client, Path(dataset)
        if fresh:
            C.FACTS.clear()
        self.prompt = hashlib.sha256(PROMPT.encode()).hexdigest()[:8]
        for k in [k for k, v in C.FACTS.items() if v.get("prompt") not in (None, self.prompt) and client and client.key]:
            del C.FACTS[k]  # written with an older prompt

    def run(self, wanted, run):
        """`wanted` is [(ad, window)]. Each file or clip is viewed once, however many ads use it."""
        todo = {C.facts_key(ad, w): (ad, w) for ad, w in wanted if ad["media_path"]}
        todo = {k: v for k, v in todo.items() if k not in C.FACTS}
        try:
            for _ in range(2):
                for n, (k, (ad, w)) in enumerate([x for x in todo.items() if x[0] not in C.FACTS], 1):
                    paths = [p for p in ad["media_path"].split("\n") if p]
                    ask = (
                        f"{len(paths)} images from one gallery, in order."
                        if len(paths) > 1
                        else (
                            f"A clip of {(w[1] - w[0]) / 1000:g} seconds."
                            if w
                            else "The full video." if paths[0].endswith(".mp4") else "One image."
                        )
                    )
                    got, model, no = self.c.ask(
                        "describe", run, MODELS, PROMPT, media_parts(self.root, paths, w) + [{"text": ask}], SCHEMA, 1, "medium"
                    )
                    rec = record(got, paths[0].endswith(".mp4"), w)
                    if rec:
                        C.FACTS[k] = {**rec, "by": model, "call": no, "prompt": self.prompt}
                        llm.dump(C.STORE, C.FACTS)
                    if n % 10 == 0:
                        self.c.log(f"  describe: {n}/{len(todo)}")
        except llm.Unavailable as e:
            self.c.log(f"  {e}")


class Matcher:
    def __init__(self, client, fresh=False):
        self.c, self.saved = client, {} if fresh else llm.load(MATCHES, {})

    @staticmethod
    def item(check, ad):
        w = tuple(check["window_ms"]) if check["window_ms"] else None
        f = C.facts(ad, w) or {}
        return {
            "id": check["id"],
            **(
                {"named_creative": check["requirement"], "other_ads": check["other_ads"]}
                if "other_ads" in check
                else {"requirement": check["requirement"]}
            ),
            "copy": check["copy"],
            "language": language(ad["ad_copy"] or ""),
            "button": check["button"],
            "served": check["served"],
            "summary": f.get("summary", "no image or video"),
            "printed_text": f.get("printed_text", ""),
            "moments": [
                {"n": i, "from": C.clock(r["start_ms"]), "to": C.clock(r["end_ms"]), "shows": r["shows"]}
                for i, r in enumerate(f.get("timeline", []))
            ],
        }

    @staticmethod
    def key(item):
        return hashlib.sha256((MATCH + json.dumps(item, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()[:16]

    def run(self, checks, ads, run):
        """{check id: {"meets", "shown", "moment", "model"}}. A check whose media has no description is left out."""
        items = {
            c["id"]: self.item(c, ads[c["ad_id"]])
            for c in checks
            if not c["media"] or C.facts(ads[c["ad_id"]], tuple(c["window_ms"]) if c["window_ms"] else None)
        }
        keys = {i: self.key(x) for i, x in items.items()}
        try:
            for _ in range(2):
                todo = [x for i, x in items.items() if keys[i] not in self.saved]
                for b in range(0, len(todo), BATCH):
                    part = todo[b : b + BATCH]
                    got, model, no = self.c.ask(
                        "match", run, MATCHERS, MATCH, [{"text": json.dumps(part, ensure_ascii=False)}], MATCH_SCHEMA, len(part), "medium"
                    )
                    for g in got:
                        if g.get("id") in {x["id"] for x in part} and (g.get("shown") or "").strip():
                            self.saved[keys[g["id"]]] = {
                                "ad_id": next(c["ad_id"] for c in checks if c["id"] == g["id"]),
                                "requirement": items[g["id"]].get("requirement") or items[g["id"]]["named_creative"],
                                "meets": g["meets"],
                                "moment": g["moment"],
                                "shown": g["shown"].strip().rstrip("."),
                                "model": model,
                                "call": no,
                            }
                    llm.dump(MATCHES, self.saved)
        except llm.Unavailable as e:
            self.c.log(f"  {e}")
        return {i: self.saved[k] for i, k in keys.items() if k in self.saved}


class Comparer:
    """Settles the cases where the two checks leave no ad, or leave two for a cue that names one creative."""

    def __init__(self, client, dataset, fresh=False):
        self.c, self.root, self.saved = client, Path(dataset), {} if fresh else llm.load(COMPARISONS, {})

    @staticmethod
    def make(ads, requirement, one):
        item = {
            "requirement": requirement,
            "exactly_one": one,
            "ads": [
                {
                    "ad_id": a["ad_id"],
                    "copy": guard.quotable(a["ad_copy"] or ""),
                    "button": a["cta"] or "",
                    "media": C.media_key(a) or "",
                    "window_ms": list(w) if w else None,
                }
                for a, w in ads
            ],
        }
        return hashlib.sha256((COMPARE + json.dumps(item, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()[:16], item

    def run(self, wanted, run):
        """{key: {"ads", "why", "model"}} for [(key, item)]."""
        try:
            for k, item in dict(wanted).items():
                if k in self.saved:
                    continue
                parts = []
                for a in item["ads"]:
                    paths = [p for p in a["media"].split("\n") if p]
                    parts += [{"text": f"Media of {a['ad_id']}:" if paths else f"{a['ad_id']} has no image or video."}] + media_parts(
                        self.root, paths, a["window_ms"]
                    )
                got, model, no = self.c.ask(
                    "compare", run, COMPARERS, COMPARE, parts + [{"text": json.dumps(item, ensure_ascii=False)}], COMPARE_SCHEMA, 1, "high"
                )
                ids = {a["ad_id"] for a in item["ads"]}
                if isinstance(got, dict) and set(got["ads"]) <= ids and (not item["exactly_one"] or len(set(got["ads"])) == 1):
                    self.saved[k] = {
                        "requirement": item["requirement"],
                        "ads": sorted(set(got["ads"])),
                        "why": got["why"].strip(),
                        "model": model,
                        "call": no,
                    }
                    llm.dump(COMPARISONS, self.saved)
        except llm.Unavailable as e:
            self.c.log(f"  {e}")
        return self.saved
