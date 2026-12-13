"""Gemini REST client: persistent cache, ledger, retries, model fallback, daily-quota memory and a cost ceiling. Safe for concurrent use."""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
import threading
import time
import urllib.error
import urllib.request

from . import config
from .quota import Broker


class BudgetExceeded(RuntimeError):
    pass


class LLMUnavailable(RuntimeError):
    pass


def media_part(mime: str, data: bytes) -> dict:
    return {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}}


def estimate_input_tokens(body: dict) -> int:
    """Deliberately high estimate, used to reserve budget before a call is sent."""
    total = 0

    def walk(value):
        nonlocal total
        if isinstance(value, dict):
            inline = value.get("inline_data") or value.get("inlineData")
            if inline:
                mime = inline.get("mime_type") or inline.get("mimeType") or ""
                total += 20000 if mime.startswith("video") else 2000
                return
            for key, item in value.items():
                if key != "thoughtSignature":
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, str):
            total += len(value) // 2 + 1

    walk(body)
    return total


class LLM:
    def __init__(self, enabled: bool = True, cache_dir=None, chains: dict | None = None, upgrade: bool = False,
                 broker: Broker | None = None):
        self.enabled = enabled
        self.upgrade = upgrade
        self.cache = cache_dir or config.CACHE_DIR / "llm"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.chains = chains or config.MODEL_CHAINS
        self.ledger = config.CACHE_DIR / "ledger.jsonl"
        self.broker = broker or Broker()
        self.spent = self._total()
        self.inflight = 0.0  # worst-case cost of calls sent and not yet recorded
        self.lock = threading.RLock()
        self.local = threading.local()
        self.pending: dict[str, threading.Lock] = {}  # one lock per request key, so twins call once
        self.errors: list[str] = []

    @property
    def used_keys(self) -> list[str]:
        """Request keys used by the current thread, for that case's trace."""
        if not hasattr(self.local, "keys"):
            self.local.keys = []
        return self.local.keys

    def _total(self) -> float:
        """Every recorded call: this client's ledger and the separate Decision 1 ledger."""
        other = self.ledger.with_name("decision_ledger.jsonl")
        extra = other.read_text(encoding="utf-8").splitlines() if other.exists() else []
        return sum(r["cost_usd"] for r in self.records()) + sum(json.loads(x).get("cost_usd", 0) for x in extra if x)

    def records(self) -> list[dict]:
        if not self.ledger.exists():
            return []
        return [json.loads(x) for x in self.ledger.read_text(encoding="utf-8").splitlines() if x]

    def forget(self, key: str) -> None:
        (self.cache / f"{key}.json").unlink(missing_ok=True)

    def json(self, purpose: str, parts: list[dict], max_tokens: int = 4096) -> tuple[dict, dict]:
        """Return (parsed JSON, call metadata). Results are cached by purpose and input."""
        key = self._key(purpose, parts)

        def parse(data: dict) -> dict:
            text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
            result = json.loads(text)
            if not isinstance(result, dict):
                raise ValueError("expected a JSON object")
            return result

        body = {"contents": [{"role": "user", "parts": parts}]}
        return self._generate(purpose, key, body, max_tokens, parse, {"responseMimeType": "application/json"})

    def _key(self, purpose: str, payload) -> str:
        text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(f"{purpose}\n{text}".encode()).hexdigest()

    def _generate(self, purpose, key, body, max_tokens, parse, extra):
        self.used_keys.append(key)
        with self.lock:
            same = self.pending.setdefault(key, threading.Lock())
        with same:
            return self._answer(purpose, key, body, max_tokens, parse, extra)

    def _answer(self, purpose, key, body, max_tokens, parse, extra):
        path = self.cache / f"{key}.json"
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        chain = self.chains[purpose]
        if saved:
            cached = saved["result"], {**saved["meta"], "cached": True, "key": key}
            if not (self.upgrade and purpose == "gate" and "lite" in saved["meta"]["model"]):
                return cached
            chain = [m for m in chain if "lite" not in m]
        if not self.enabled:
            if saved:
                return cached
            raise LLMUnavailable("model calls disabled")
        settings = {"temperature": 0, "seed": 7, "maxOutputTokens": max_tokens, **extra}
        if purpose in config.THINKING:
            settings["thinkingConfig"] = {"thinkingLevel": config.THINKING[purpose]}
        encoded = json.dumps({**body, "generationConfig": settings}).encode()
        tokens_in = estimate_input_tokens(body)
        errors = []
        for model in chain:
            for project, api_key in self.broker.open_projects(model):
                for attempt in range(4):
                    worst = self._reserve(model, tokens_in, max_tokens, project)
                    try:
                        result, meta = self._call(model, encoded, purpose, key, parse, api_key)
                    except urllib.error.HTTPError as err:
                        detail = err.read().decode(errors="replace")
                        errors.append(f"{model}:{err.code}")
                        self.errors.append(f"{purpose} {model} HTTP {err.code}")
                        if err.code == 429 and "PerDay" in detail:
                            self.broker.exhaust(project, model)  # this project is done with it until the reset
                        elif err.code == 429 and attempt < 3:
                            time.sleep(20 * (attempt + 1))
                            continue
                        elif err.code in (404, 429):
                            self.broker.drop(project, model)
                        elif err.code in (500, 502, 503, 504) and attempt < 2:
                            time.sleep(5 * (attempt + 1))
                            continue
                        break
                    # OSError covers URLError, timeouts and resets; HTTPException covers truncated replies.
                    except (OSError, http.client.HTTPException, ValueError, KeyError) as err:
                        errors.append(f"{model}:{type(err).__name__}")
                        if attempt < 3:
                            time.sleep(5 * (attempt + 1))
                            continue
                        break
                    finally:
                        with self.lock:
                            self.inflight -= worst
                    temporary = path.with_suffix(f".{threading.get_ident()}.tmp")
                    temporary.write_text(json.dumps({"result": result, "meta": meta}, ensure_ascii=False),
                                         encoding="utf-8")
                    os.replace(temporary, path)
                    return result, {**meta, "cached": False, "key": key}
        if saved:
            return cached
        raise LLMUnavailable("all models failed: " + ", ".join(errors[-6:]))

    def _reserve(self, model: str, tokens_in: int, max_tokens: int, project: str) -> float:
        """Refuse a call past the run's call limit or whose worst case would pass the ceiling; else reserve it."""
        price_in, price_out = config.PRICES[model]
        worst = (tokens_in * price_in + max_tokens * price_out) / 1e6
        with self.lock:
            self.spent = self._total()
            if self.spent + self.inflight + worst > config.MAX_COST_USD:
                raise BudgetExceeded(f"cost ceiling ${config.MAX_COST_USD:.2f}: spent ${self.spent:.4f}, "
                                     f"next call could cost ${worst:.4f}")
            self.inflight += worst
        try:
            self.broker.acquire(project, model)
        except OverflowError as err:
            with self.lock:
                self.inflight -= worst
            raise BudgetExceeded(str(err)) from None
        return worst

    def _call(self, model: str, body: bytes, purpose: str, key: str, parse, api_key: str) -> tuple:
        request = urllib.request.Request(
            f"{config.API_BASE}/models/{model}:generateContent", data=body,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"})
        started = time.time()
        with urllib.request.urlopen(request, timeout=180) as response:
            data = json.load(response)
        usage = data.get("usageMetadata", {})
        tokens_in = usage.get("promptTokenCount", 0)
        tokens_out = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
        price_in, price_out = config.PRICES[model]
        cost = (tokens_in * price_in + tokens_out * price_out) / 1e6
        record = {"key": key, "purpose": purpose, "model": model, "model_version": data.get("modelVersion"),
                  "input_tokens": tokens_in, "output_tokens": tokens_out, "cost_usd": cost,
                  "seconds": round(time.time() - started, 2), "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        with self.lock, self.ledger.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record) + "\n")
        # Parse after recording so that a malformed reply is still counted.
        return parse(data), record
