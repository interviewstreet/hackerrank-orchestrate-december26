"""One place that paces, counts and prices every Deep Agent model call."""
from __future__ import annotations

import json
import threading
import time

from langchain_core.callbacks import BaseCallbackHandler

from agent import config
from agent.llm import BudgetExceeded

MIN_INTERVAL_S = {"gemini-3.5-flash-lite": 4.5, "gemini-3.1-flash-lite": 4.5}  # about 13 requests a minute
_lock = threading.Lock()
_last: dict[str, float] = {}


def spent() -> float:
    total = 0.0
    for name in ("ledger.jsonl", "decision_ledger.jsonl"):
        path = config.CACHE_DIR / name
        if path.exists():
            total += sum(json.loads(x)["cost_usd"] for x in path.read_text(encoding="utf-8").splitlines() if x)
    return total


class Meter(BaseCallbackHandler):
    raise_error = True

    def __init__(self, model: str, calls: list):
        self.model, self.calls, self.started = model, calls, {}
        self.pace = model  # calls are spaced per project and model

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        if spent() >= config.MAX_COST_USD - 0.003:
            raise BudgetExceeded("cost ceiling")
        with _lock:
            wait = MIN_INTERVAL_S.get(self.model, 6) - (time.time() - _last.get(self.pace, 0))
            if wait > 0:
                time.sleep(wait)
            _last[self.pace] = time.time()
        self.started[run_id] = time.time()

    def on_llm_end(self, response, *, run_id, **kwargs):
        usage = getattr(response.generations[0][0].message, "usage_metadata", None) or {}
        tokens_in, tokens_out = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
        price_in, price_out = config.PRICES[self.model]
        record = {"key": f"agent-{run_id}", "purpose": "deep_agent", "model": self.model, "input_tokens": tokens_in,
                  "output_tokens": tokens_out, "cost_usd": (tokens_in * price_in + tokens_out * price_out) / 1e6,
                  "seconds": round(time.time() - self.started.pop(run_id, time.time()), 2),
                  "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        self.calls.append(record)
        with _lock, (config.CACHE_DIR / "ledger.jsonl").open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record) + "\n")
