"""Client for Gemini Decision 1 (Decisions API, google-genai >= 3.2).

Several questions about one input go in one request. Replies are cached, usage is written to its own ledger,
the free-tier token and request rates are respected, and every failure returns None so the caller can fall back
to the deterministic path.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import deque

from agent import config
from agent.llm import estimate_input_tokens
from agent.quota import key_value

MODEL = "gemini-decision-1"
PRICE_PER_M_INPUT = 0.10          # paid list price; output is always 0 tokens. Free tier bills nothing.
FREE_RPM, FREE_TPM = 200, 50_000  # published free-tier limits, read 2026-12-12; "not guaranteed"


def noul(instructions: str) -> dict:
    return {"type": "noul", "instructions": instructions}


def choice(instructions: str, options: dict[str, str]) -> dict:
    return {"type": "choice", "instructions": instructions, "criteria": options}


def _estimate(input_blocks, questions) -> int:
    """High token estimate; attached media is counted by kind, not by the length of its base64 text."""
    blocks = input_blocks if isinstance(input_blocks, list) else [input_blocks]
    media = [b for b in blocks if isinstance(b, dict) and "data" in b]
    rest = [b for b in blocks if not (isinstance(b, dict) and "data" in b)]
    return (sum(20000 if b.get("type") == "video" else 2000 for b in media)
            + estimate_input_tokens({"input": rest, "questions": questions}))


def _sdk_transport():
    from google import genai

    client = genai.Client(api_key=key_value("LLM_API_KEY"), http_options={"api_version": "v1beta"})

    def send(input_blocks, questions):
        reply = client.decisions.create(model=MODEL, input=input_blocks, questions=questions)
        return reply.model_dump(mode="json", by_alias=True)

    return send


class Decisions:
    def __init__(self, transport=None, cache_dir=None, ledger=None, clock=time.time, sleep=time.sleep,
                 enabled: bool = True):
        self.transport = transport
        self.cache = cache_dir or config.CACHE_DIR / "decisions"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.ledger = ledger or config.CACHE_DIR / "decision_ledger.jsonl"
        self.shared = None if ledger else config.CACHE_DIR / "ledger.jsonl"  # generation spend, same ceiling
        self.clock, self.sleep, self.enabled = clock, sleep, enabled
        self.window: deque = deque()  # [time, tokens] of requests in the last minute
        self.lock = threading.Lock()
        self.errors: list[str] = []

    def spent(self) -> float:
        return sum(json.loads(x)["cost_usd"] for path in (self.ledger, self.shared) if path and path.exists()
                   for x in path.read_text(encoding="utf-8").splitlines() if x)

    def _wait_for_room(self, tokens: int) -> list:
        """Reserve room in the last minute's window; the caller replaces the estimate with actual usage."""
        while True:
            with self.lock:
                now = self.clock()
                while self.window and now - self.window[0][0] >= 60:
                    self.window.popleft()
                used = sum(t for _, t in self.window)
                if not self.window or (len(self.window) < FREE_RPM and used + tokens <= FREE_TPM):
                    entry = [now, tokens]
                    self.window.append(entry)
                    return entry
                pause = 60 - (now - self.window[0][0]) + 0.1
            self.sleep(pause)

    def ask(self, input_blocks, questions: dict[str, dict]) -> dict | None:
        """Return {question_id: answer} for all questions, or None if no trustworthy reply is available."""
        payload = json.dumps([MODEL, input_blocks, questions], sort_keys=True, ensure_ascii=False)
        path = self.cache / f"{hashlib.sha256(payload.encode()).hexdigest()}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))["answers"]
        if not self.enabled:
            return None
        estimate = _estimate(input_blocks, questions)
        if estimate > FREE_TPM:
            self.errors.append("input larger than the per-minute token limit")
            return None
        if self.spent() + estimate * PRICE_PER_M_INPUT / 1e6 > config.MAX_COST_USD:
            self.errors.append("cost ceiling")
            return None
        reserved = self._wait_for_room(estimate)
        started = self.clock()
        try:
            self.transport = self.transport or _sdk_transport()
            reply = self.transport(input_blocks, questions)
            answers = reply["answers"]
            if set(answers) != set(questions):
                raise ValueError("reply does not answer every question")
        except Exception as err:  # any failure means: use the fallback
            self.errors.append(f"{type(err).__name__}: {str(err)[:160]}")
            return None
        tokens = (reply.get("usage") or {}).get("total_input_tokens") or estimate
        reserved[1] = tokens
        record = {"model": MODEL, "input_tokens": tokens, "questions": len(questions),
                  "cost_usd": tokens * PRICE_PER_M_INPUT / 1e6, "seconds": round(self.clock() - started, 3)}
        with self.ledger.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record) + "\n")
        path.write_text(json.dumps({"answers": answers}, ensure_ascii=False), encoding="utf-8")
        return answers
