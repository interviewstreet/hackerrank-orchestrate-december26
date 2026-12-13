"""Writes one trace file per case while the case runs.

The evaluator reads these files, so anything missing here cannot be checked.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any

from . import config
from .briefs import Brief, Conflict
from .data import Case
from .performance import Result

RUNNING = "running"
COMPLETE = "complete"
FAILED = "failed"


class SecretInTrace(RuntimeError):
    """The API key was about to be written to a file."""


def _plain(value: Any) -> Any:
    """Turn values that JSON does not know into ones it does."""
    if isinstance(value, Fraction):
        return int(value) if value.denominator == 1 else float(value)
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    raise TypeError(f"Cannot save a {type(value).__name__} in a trace")


class Trace:
    def __init__(self, case_id: str, run_id: str, folder: Path = config.TRACES_DIR) -> None:
        self.path = folder / f"{case_id}.json"
        # An interrupted attempt already cost money, so its calls are kept.
        earlier: list[dict[str, Any]] = []
        if self.path.is_file():
            before = json.loads(self.path.read_text(encoding="utf-8"))
            attempt = {name: before.get(name) for name in ("run_id", "status", "started_at", "error", "model_calls")}
            earlier = [*before.get("earlier_attempts", []), attempt]
        self._data: dict[str, Any] = {
            "case_id": case_id,
            "run_id": run_id,
            "status": RUNNING,
            "started_at": self._now(),
            "steps": [],
            "model_calls": [],
            "final_row": None,
        }
        if earlier:
            self._data["earlier_attempts"] = earlier

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def step(self, name: str, **details: Any) -> None:
        """Record one step and save, so a crash still leaves a useful trace."""
        self._data["steps"].append({"step": name, "at": self._now(), **details})
        self._save()

    def call(self, call: dict[str, Any]) -> None:
        """Record one Claude call. Pass this method to `Claude.ask`."""
        self._data["model_calls"].append(call)
        self._save()

    def evidence(self, case: Case, brief: Brief, conflicts: list[Conflict], results: list[Result]) -> None:
        """Record what the agent retrieved and what it was not allowed to use."""
        self.step("get_request", request=case.request)
        self.step("get_brief", file=brief.file, campaign_id=brief.campaign_id, conflicts=conflicts)
        self.step("get_performance", results=results)
        self.step("hidden_records", records=case.hidden)

    def finish(self, row: dict[str, Any]) -> None:
        """Save the exact CSV row as the final plan."""
        self._data |= {"status": COMPLETE, "finished_at": self._now(), "final_row": row}
        self._save()

    def fail(self, reason: str) -> None:
        self._data |= {"status": FAILED, "finished_at": self._now(), "error": reason}
        self._save()

    def _save(self) -> None:
        text = json.dumps(self._data, ensure_ascii=False, indent=1, default=_plain)
        key = config.api_key()
        if key and key in text:
            raise SecretInTrace(f"Refused to write {self.path.name}: it contains the API key")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Write a temporary file first, so a trace is never half written.
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(text + "\n", encoding="utf-8")
        os.replace(temporary, self.path)
