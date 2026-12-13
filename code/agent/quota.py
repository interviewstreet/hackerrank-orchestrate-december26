"""Central quota broker: which authorized project serves a call, shared by every thread of a run.

Each API key belongs to its own project with its own free-tier limits. The broker spaces calls per project and
model, remembers a model that has used up a project's daily quota, and counts calls against the run limit. It never
retries a project that reported its daily quota as used up.
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone

from . import config

# Only keys whose projects were observed on free-tier quotas. A third key with unverified billing is not used.
PROJECTS = (("primary", "LLM_API_KEY"), ("secondary", "LLM_API_KEY_3"))


def quota_day() -> str:
    """Free-tier daily quotas reset at midnight Pacific time."""
    return (datetime.now(timezone.utc) - timedelta(hours=8)).date().isoformat()


def key_value(name: str) -> str | None:
    value = os.environ.get(name)
    env = config.REPO_ROOT / ".env"
    if not value and env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            left, _, right = line.partition("=")
            if left.strip() == name:
                value = right.strip().strip("\"'")
    return value or None


class Broker:
    def __init__(self, state=None, projects=PROJECTS, keys=key_value):
        self.state = state or config.CACHE_DIR / "quota.json"
        self.projects, self.keys = projects, keys
        self.lock = threading.Lock()
        self.calls = 0
        self.unavailable: set[tuple[str, str]] = set()  # this run only: missing model or persistent rate limit
        self.next_at: dict[tuple[str, str], float] = {}

    def _spent(self) -> dict[str, list[str]]:
        if not self.state.exists():
            return {}
        saved = json.loads(self.state.read_text(encoding="utf-8"))
        return saved.get("projects", {}) if saved.get("day") == quota_day() else {}

    def open_projects(self, model: str) -> list[tuple[str, str]]:
        """(project, key) pairs that may still serve this model."""
        with self.lock:
            spent = self._spent()
            found = []
            for project, name in self.projects:
                if model in spent.get(project, []) or (project, model) in self.unavailable:
                    continue
                key = self.keys(name)
                if key:
                    found.append((project, key))
            return found

    def exhaust(self, project: str, model: str) -> None:
        with self.lock:
            spent = self._spent()
            spent[project] = sorted(set(spent.get(project, [])) | {model})
            self.state.parent.mkdir(parents=True, exist_ok=True)
            self.state.write_text(json.dumps({"day": quota_day(), "projects": spent}), encoding="utf-8")

    def drop(self, project: str, model: str) -> None:
        with self.lock:
            self.unavailable.add((project, model))

    def acquire(self, project: str, model: str) -> None:
        """Count the call and wait for this project's next slot for the model."""
        with self.lock:
            if self.calls >= config.MAX_CALLS:
                raise OverflowError(f"call limit {config.MAX_CALLS} reached for this run")
            self.calls += 1
            now = time.time()
            start = max(now, self.next_at.get((project, model), 0))
            self.next_at[(project, model)] = start + config.MIN_INTERVAL_S
        if start > now:
            time.sleep(start - now)
