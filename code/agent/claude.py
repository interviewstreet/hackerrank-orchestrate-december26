"""The only place that calls the Claude API.

Every call goes through `Claude.ask`, which reserves money first, records tokens and
cost, and returns a checked JSON answer.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import anthropic
import httpx2

from . import config, pricing
from .budget import SpendGuard

FALLBACK_BETA = "server-side-fallback-2026-07-01"
DECLINED = "declined"
CUT_OFF = "cut_off"
API_ERROR = "api_error"
BAD_ANSWER = "bad_answer"


class ClaudeError(RuntimeError):
    """A call gave no usable answer. `kind` says why."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind

    @property
    def is_temporary(self) -> bool:
        """True if the same call may work later, such as after a network error."""
        return self.kind == API_ERROR


@dataclass(frozen=True)
class Image:
    """An image to show Claude. Traces keep only where it came from."""

    data: bytes
    media_type: str
    source: str
    timestamp_s: float | None = None
    tokens: int = pricing.MOST_IMAGE_TOKENS  # used to reserve money before a call

    def for_api(self) -> dict[str, Any]:
        encoded = base64.standard_b64encode(self.data).decode("ascii")
        return {"type": "image", "source": {"type": "base64", "media_type": self.media_type, "data": encoded}}

    def for_trace(self) -> dict[str, Any]:
        return {
            "type": "image",
            "source": self.source,
            "timestamp_s": self.timestamp_s,
            "sha256": hashlib.sha256(self.data).hexdigest(),
        }


Content = Sequence[str | Image]
Recorder = Callable[[dict[str, Any]], None]


class Claude:
    """A small wrapper around the official SDK."""

    def __init__(self, guard: SpendGuard, client: Any = None, answers: Path | None = config.ANSWERS_DIR) -> None:
        """`answers` is where paid answers are kept for reuse. None turns this off."""
        self.guard = guard
        self._answers = answers
        if client is None:
            key = config.api_key()
            if key is None:
                raise ClaudeError(API_ERROR, f"{config.KEY_NAME} is missing. See code/.env.example.")
            client = anthropic.Anthropic(api_key=key, max_retries=config.API_RETRIES)
        self._client = client

    def ask(
        self,
        label: str,
        system: str,
        content: Content,
        schema: dict[str, Any],
        record: Recorder,
        max_tokens: int = 8_000,
        effort: str = config.EFFORT,
        look: int = 1,
    ) -> dict[str, Any]:
        """Send one request and return Claude's answer as JSON that follows `schema`.

        An identical question is not paid for twice: the saved answer is returned. Give
        a different `look` number to ask the same question again independently.
        `record` receives the full call for the trace, whether or not it succeeds.
        """
        texts = [part for part in content if isinstance(part, str)]
        size = len("".join([system, *texts, json.dumps(schema)]).encode("utf-8"))
        images = sum(part.tokens for part in content if isinstance(part, Image))
        reserved = pricing.highest_cost(size, images, max_tokens)
        call: dict[str, Any] = {
            "label": label,
            "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "requested_model": config.MODEL,
            "effort": effort,
            "system": system,
            "content": [part if isinstance(part, str) else part.for_trace() for part in content],
        }
        parts = [part if isinstance(part, str) else hashlib.sha256(part.data).hexdigest() for part in content]
        question = json.dumps([config.MODEL, effort, max_tokens, system, parts, schema, look], sort_keys=True)
        saved = self._answers and self._answers / f"{hashlib.sha256(question.encode()).hexdigest()[:24]}.json"
        if saved and saved.is_file():
            earlier = json.loads(saved.read_text(encoding="utf-8"))
            record(call | earlier | {"reused": True, "cost_usd": 0.0, "first_cost_usd": earlier["cost_usd"]})
            return self._read(earlier["stop_reason"], earlier["response"])

        self.guard.reserve(reserved)
        started = time.monotonic()
        cost = reserved  # if the call breaks off, it may still be billed, so count the most
        try:
            message = self._send(system, content, schema, max_tokens, effort)
            usage = pricing.read_usage(message, config.MODEL)
            cost = sum(item.cost_usd for item in usage)
            text = "".join(block.text for block in message.content if block.type == "text")
            call |= {
                "answered_by": message.model,
                "stop_reason": message.stop_reason,
                "response": text,
                "usage": [
                    {**asdict(item), "cost_usd": item.cost_usd, "price_is_known": item.price_is_known}
                    for item in usage
                ],
            }
            answer = self._read(message.stop_reason, text)
            if saved:
                kept = {name: call[name] for name in ("answered_by", "stop_reason", "response", "usage")}
                self._save(saved, kept | {"answered_at": call["started_at"], "cost_usd": cost})
            return answer
        except anthropic.APIConnectionError as error:
            raise ClaudeError(API_ERROR, f"No connection to Claude: {type(error).__name__}") from error
        except anthropic.APIStatusError as error:
            if error.status_code >= 400:
                cost = 0.0  # refused before Claude started, so nothing was billed
            raise ClaudeError(API_ERROR, f"Claude returned error {error.status_code}: {error.message}") from error
        except (anthropic.APIError, httpx2.HTTPError) as error:
            raise ClaudeError(API_ERROR, f"The answer broke off: {type(error).__name__}") from error
        finally:
            self.guard.settle(reserved, cost, label)
            call |= {"cost_usd": cost, "seconds": round(time.monotonic() - started, 2)}
            record(call)

    @staticmethod
    def _save(path: Path, answer: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(f".{threading.get_ident()}.tmp")
        temporary.write_text(json.dumps(answer, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(temporary, path)

    def _send(self, system: str, content: Content, schema: dict[str, Any], max_tokens: int, effort: str) -> Any:
        parts = [{"type": "text", "text": part} if isinstance(part, str) else part.for_api() for part in content]
        with self._client.beta.messages.stream(
            model=config.MODEL,
            max_tokens=max_tokens,
            thinking={"type": "adaptive"},
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
            # The instructions are the same for many cases, so they are cached.
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": parts}],
            betas=[FALLBACK_BETA],
            fallbacks="default",
        ) as stream:
            return stream.get_final_message()

    @staticmethod
    def _read(stop_reason: str | None, text: str) -> dict[str, Any]:
        if stop_reason == "refusal":
            raise ClaudeError(DECLINED, "Claude and the fallback model declined this request")
        if stop_reason == "max_tokens":
            raise ClaudeError(CUT_OFF, "The answer was cut off before it finished")
        try:
            answer = json.loads(text)
        except json.JSONDecodeError as error:
            raise ClaudeError(BAD_ANSWER, f"The answer is not valid JSON: {error}") from error
        if not isinstance(answer, dict):
            raise ClaudeError(BAD_ANSWER, "The answer is not a JSON object")
        return answer
