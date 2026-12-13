"""Describes every creative file once and saves the result for reuse.

A description is saved as soon as it is ready. Running this again only describes what
is missing, or what changed.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import config, creative
from .budget import SpendLimitReached
from .claude import Claude, ClaudeError, Recorder
from .data import Dataset, media_files
from .media import MediaError, file_hash

WORKERS = 4


def file_groups(dataset: Dataset) -> list[list[str]]:
    """Return what to describe: single files, and carousels as one group.

    Identical files count once. Client files come first, then peer files.
    """
    ads = sorted(dataset.ads.values(), key=lambda ad: ad["ad_source"] != "campaign")
    groups: dict[frozenset[str], list[str]] = {}
    for ad in ads:
        files = media_files(ad)
        if files:
            groups.setdefault(frozenset(file_hash(dataset.folder / file) for file in files), files)
    # An image can be an ad of its own and also a card in a carousel. Then it counts for both.
    return list(groups.values())


class Library:
    def __init__(self, dataset: Path, folder: Path = config.DESCRIPTIONS_DIR) -> None:
        self.dataset = dataset
        self.folder = folder

    def path(self, files: list[str]) -> Path:
        """Name the result after everything that shapes it: files, prompt, format and model."""
        parts = [file_hash(self.dataset / file) for file in files]
        parts += [creative._prompt("creative_tags"), json.dumps(creative.TAGS_SCHEMA), config.MODEL, config.EFFORT]
        return self.folder / f"{hashlib.sha256('|'.join(parts).encode()).hexdigest()[:20]}.json"

    def get(self, files: list[str]) -> dict[str, Any] | None:
        path = self.path(files)
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def add(self, claude: Claude, files: list[str], record: Recorder = lambda call: None) -> dict[str, Any]:
        calls: list[dict[str, Any]] = []

        def keep(call: dict[str, Any]) -> None:
            calls.append(call)
            record(call)

        tags = creative.describe(claude, self.dataset, files, keep)
        entry = {"files": files, "tags": tags, "model_call": calls[-1]}
        path = self.path(files)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(entry, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(temporary, path)
        return entry


def describe_all(
    claude: Claude,
    library: Library,
    groups: list[list[str]],
    report: Callable[[str], None] = print,
    record: Recorder = lambda call: None,
) -> dict[str, str]:
    """Describe every missing group. Return the problems by file, empty if there are none."""
    missing = [files for files in groups if library.get(files) is None]
    report(f"{len(groups) - len(missing)} descriptions ready, {len(missing)} to do")

    def work(files: list[str]) -> tuple[str, str | None]:
        try:
            library.add(claude, files, record)
        except (ClaudeError, MediaError, SpendLimitReached) as error:
            return files[0], f"{type(error).__name__}: {error}"
        return files[0], None

    problems = {}
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        # The first call runs alone, so the others can reuse its cached instructions.
        results = [work(missing[0])] if missing else []
        results += pool.map(work, missing[1:])
    for file, problem in results:
        if problem:
            problems[file] = problem
            report(f"{file}: {problem}")
    return problems
