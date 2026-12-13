"""Shared Gemini client. Standard library only, key from GEMINI_API_KEY, every counted call logged.

Replies are saved by the stage that asked, so a rerun needs no key or network.
"""

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

LIBRARY = Path(__file__).resolve().parent / "library"
CALLS = LIBRARY / "model_calls.json"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
PAUSE = 4.0  # seconds between calls, to stay inside free-tier requests per minute


class Unavailable(Exception):
    pass


def load(path, default):
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else default


def dump(path, data):
    """Write to a second file and swap it in, so a stop halfway cannot damage the saved replies."""
    new = path.with_name(path.name + ".tmp")
    new.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf8", newline="\n")
    for wait in (0.1, 0.5, 2.0, None):
        try:
            os.replace(new, path)
            return
        except PermissionError:  # Windows refuses while another program, such as a virus scanner, has the file open
            if wait is None:
                raise
            time.sleep(wait)


class Client:
    def __init__(self, offline=False, log=print):
        self.key = "" if offline else os.environ.get("GEMINI_API_KEY", "").strip()
        self.calls, self.log, self.spent, self.last = load(CALLS, []), log, set(), 0.0

    def ask(self, stage, run, models, system, parts, schema, n_items, thinking="low"):
        """Try each model in turn. Returns (parsed JSON, model name, call number) or raises Unavailable."""
        if not self.key:
            raise Unavailable("GEMINI_API_KEY is not set")
        for model in models:
            if model in self.spent:
                continue
            try:
                r = self._post(model, system, parts, schema, thinking)
            except Unavailable as e:
                self.log(f"  {stage}: {e}")
                self.spent.add(model)
                continue
            u, no, name = r.get("usageMetadata", {}), len(self.calls) + 1, r.get("modelVersion", model)
            self.calls.append(
                {
                    "call": no,
                    "stage": stage,
                    "run": run,
                    "model": name,
                    "items": n_items,
                    "input_tokens": u.get("promptTokenCount", 0),
                    "output_tokens": u.get("candidatesTokenCount", 0),
                    "thinking_tokens": u.get("thoughtsTokenCount", 0),
                }
            )
            dump(CALLS, self.calls)
            try:
                return (
                    json.loads("".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"] if not p.get("thought"))),
                    name,
                    no,
                )
            except (KeyError, IndexError, ValueError, TypeError) as e:
                self.log(f"  {stage}: unreadable reply from {model} ({type(e).__name__})")
                return [], name, no
        raise Unavailable(f"{stage}: no model available")

    def _post(self, model, system, parts, schema, thinking):
        cfg = {"responseMimeType": "application/json", "responseSchema": schema, "seed": 7, "maxOutputTokens": 32000}
        if not model.startswith("gemma"):  # Gemma rejects a thinking level
            cfg["thinkingConfig"] = {"thinkingLevel": thinking}
        body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": parts}], "generationConfig": cfg}
        rq = urllib.request.Request(
            URL.format(model), json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": self.key}
        )
        for wait in (5, 20, 60, None):
            time.sleep(max(0.0, self.last + PAUSE - time.time()))
            self.last = time.time()
            try:
                with urllib.request.urlopen(rq, timeout=240) as f:
                    return json.load(f)
            except urllib.error.HTTPError as e:
                msg = e.read().decode(errors="replace").replace(self.key, "[key]")
                if e.code == 429 and ("PerDay" in msg or "per day" in msg):
                    raise Unavailable(f"{model} daily free quota used")
                if e.code not in (429, 500, 502, 503, 504) or wait is None:
                    raise Unavailable(f"{model} HTTP {e.code}: {' '.join(msg.split())[:300]}")
                m = re.search(r'"retryDelay":\s*"(\d+)', msg)
                wait = max(wait, int(m[1]) + 1) if m else wait
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if wait is None:
                    raise Unavailable(f"{model} {type(e).__name__}")
            time.sleep(wait)
