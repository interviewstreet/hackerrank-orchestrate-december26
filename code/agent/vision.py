"""Creative checks by looking. Two Gemini vision models view the served image or clip and judge the signed requirement.

They see the media, the copy and the button. They do not see results, costs or each other's answer.
A third model settles a split. The verdict decides whether an ad may run in a slot. It never sets an amount.
"""

import base64
import hashlib
import json
from pathlib import Path

from . import guard, llm

PROMPT = (Path(__file__).resolve().parent / "prompts" / "look.md").read_text(encoding="utf8")
STORE = llm.LIBRARY / "looks.json"
READERS = {"a": ["gemini-3.5-flash-lite"], "b": ["gemini-3.1-flash-lite"]}
REFEREE = ["gemini-3.6-flash", "gemini-3-flash-preview"]
S = {"type": "STRING"}
SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "required": ["id", "seen", "meets", "confidence"],
        "properties": {"id": S, "seen": S, "meets": {"type": "BOOLEAN"}, "confidence": {"type": "NUMBER"}},
    },
}


def make_check(ad, requirement, window=None, rivals=()):
    paths = [p for p in (ad["media_path"] or "").split("\n") if p]
    served = (
        "text only, no image"
        if not paths
        else (
            f"{len(paths)} images in a gallery"
            if len(paths) > 1
            else (
                "one image"
                if not paths[0].endswith(".mp4")
                else (
                    f"video clip {window[0] / 1000:g}s to {window[1] / 1000:g}s, {(window[1] - window[0]) / 1000:g} seconds long"
                    if window
                    else "the full video"
                )
            )
        )
    )
    c = {
        "ad_id": ad["ad_id"],
        "media": paths,
        "window_ms": list(window) if window else None,
        "copy": guard.quotable(ad["ad_copy"] or ""),
        "button": ad["cta"] or "",
        "served": served,
        "requirement": requirement,
    }
    if rivals:
        c["other_ads"] = list(rivals)
    return {"id": key_of(c), **c}


def key_of(c):
    return hashlib.sha256((PROMPT + json.dumps(c, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()[:16]


def media_parts(root, paths, window=None):
    """The images or clips of an ad in the form the API takes. A short window is sampled more finely."""
    out = []
    for p in paths:
        f = root / p
        if not f.exists():
            f = root / "media" / p
        video = p.endswith(".mp4")
        part = {"inlineData": {"mimeType": "video/mp4" if video else "image/jpeg", "data": base64.b64encode(f.read_bytes()).decode()}}
        if video:
            part["videoMetadata"] = {"fps": 8 if window and window[1] - window[0] <= 2000 else 4 if window else 2}
            if window:
                part["videoMetadata"].update(startOffset=f"{window[0] / 1000:g}s", endOffset=f"{window[1] / 1000:g}s")
        out.append(part)
    return out


class Viewer:
    def __init__(self, client, dataset, fresh=False):
        self.c, self.root, self.saved = client, Path(dataset), {} if fresh else llm.load(STORE, {})

    def _pass(self, checks, models, name, run):
        groups = {}
        for c in checks:
            if name not in self.saved.get(c["id"], {}):
                groups.setdefault((tuple(c["media"]), tuple(c["window_ms"] or ())), []).append(c)
        for n, part in enumerate(groups.values(), 1):
            text = json.dumps(
                [
                    {
                        "id": c["id"],
                        "copy": c["copy"],
                        "button": c["button"],
                        "served": c["served"],
                        **(
                            {"named_creative": c["requirement"], "other_ads": c["other_ads"]}
                            if "other_ads" in c
                            else {"requirement": c["requirement"]}
                        ),
                    }
                    for c in part
                ],
                ensure_ascii=False,
            )
            got, model, no = self.c.ask(
                "look",
                run,
                models,
                PROMPT,
                media_parts(self.root, part[0]["media"], part[0]["window_ms"]) + [{"text": "Checks for this creative:\n" + text}],
                SCHEMA,
                len(part),
                "low",
            )
            by = {g.get("id"): g for g in got}
            for c in part:
                g = by.get(c["id"])
                if g and isinstance(g.get("meets"), bool):
                    self.saved.setdefault(c["id"], {k: c[k] for k in ("ad_id", "window_ms", "requirement")})[name] = {
                        "meets": g["meets"],
                        "seen": g["seen"],
                        "confidence": g.get("confidence"),
                        "model": model,
                        "call": no,
                    }
            llm.dump(STORE, self.saved)
            if n % 10 == 0 or n == len(groups):
                self.c.log(f"  look {name}: {n}/{len(groups)} creatives")

    def run(self, checks, run, second):
        """`second(check)` gives the verdict of the model that read the description. A conflict with it also goes to the referee."""
        checks = list({c["id"]: c for c in checks}.values())
        try:
            for _ in range(2):
                for name, models in READERS.items():
                    self._pass(checks, models, name, run)
            split = [
                c
                for c in checks
                if len({self.saved.get(c["id"], {}).get(k, {}).get("meets") for k in ("a", "b")} | ({second(c)} - {None})) > 1
            ]
            self.c.log(f"  look: viewers and the description reader disagree on {len(split)} of {len(checks)}")
            self._pass(split, REFEREE, "referee", run)
        except llm.Unavailable as e:
            self.c.log(f"  {e}")
        return {c["id"]: self.saved.get(c["id"]) for c in checks}

    @staticmethod
    def verdict(s):
        """The referee's verdict if there was one, else the agreed one, else None."""
        v = {k: s[k]["meets"] for k in ("a", "b", "referee") if s and k in s}
        if "referee" in v:
            return v["referee"]
        return v["a"] if len(v) == 2 and v["a"] == v["b"] else None
