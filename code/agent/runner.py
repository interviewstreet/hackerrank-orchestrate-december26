"""Runs many requests at once, and continues an interrupted run without losing work or cost.

Everything about one run is in its own folder: the traces, the calls that prepared the
creative descriptions, and the resulting CSV.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config, fingerprint, library
from .budget import SpendLimitReached
from .claude import Claude, ClaudeError
from .data import Dataset, media_files
from .media import MediaError, file_hash, is_video
from .output import build_row, write_csv
from .pipeline import Tools, run_case
from .speech import transcribe
from .trace import COMPLETE, Trace

WORKERS = 8
MOST_FAILURES_IN_A_ROW = 5  # then something is wrong with the connection or the setup
DONE = "done"
STOPPED = "stopped"


class RunError(RuntimeError):
    """The run cannot start or finish. Running the same command again continues it."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def version(dataset: Path) -> str:
    """A checksum of everything that shapes the answers: code, prompts and dataset."""
    parts = [config.MODEL, config.EFFORT, json.dumps(fingerprint.fingerprint(dataset), sort_keys=True)]
    for path in sorted([*config.CODE_DIR.glob("agent/*.py"), *config.PROMPTS_DIR.glob("*.md")]):
        parts.append(f"{path.name} {hashlib.sha256(path.read_bytes()).hexdigest()}")
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:16]


class Run:
    """The folder of one run. `run.json` says what it covers and how far it got."""

    def __init__(self, folder: Path, info: dict[str, Any]) -> None:
        self.folder = folder
        self.info = info
        self.traces = folder / "traces"
        self._lock = threading.Lock()

    @classmethod
    def open(cls, case_ids: Sequence[str], code_version: str, is_fresh: bool, folder: Path | None = None) -> Run:
        """Continue the latest unfinished run of the same work, or start a new one.

        A run is never continued after the code, prompts or dataset changed, so one
        result never mixes two versions.
        """
        folder = folder or config.RUNS_DIR
        same = {"cases": list(case_ids), "version": code_version, "fresh": is_fresh}
        for path in sorted(folder.glob("*/run.json"), reverse=True):
            info = json.loads(path.read_text(encoding="utf-8"))
            if info["status"] != DONE and all(info[name] == value for name, value in same.items()):
                info["resumed_at"] = [*info.get("resumed_at", []), _now()]
                run = cls(path.parent, info)
                run.save()
                return run
        started = datetime.now(timezone.utc)
        run_id = f"run-{started:%Y%m%d-%H%M%S-%f}"[:-3]
        run = cls(folder / run_id, {"run_id": run_id, "started_at": _now(), "status": "running", **same})
        run.save()
        return run

    @property
    def id(self) -> str:
        return self.info["run_id"]

    @property
    def was_resumed(self) -> bool:
        return bool(self.info.get("resumed_at"))

    def save(self, **changes: Any) -> None:
        self.info |= changes
        self.folder.mkdir(parents=True, exist_ok=True)
        temporary = self.folder / "run.tmp"
        temporary.write_text(json.dumps(self.info, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(temporary, self.folder / "run.json")

    def record_preparation(self, call: dict[str, Any]) -> None:
        """Keep the calls that describe creatives, because they are part of the run's cost."""
        with self._lock, (self.folder / "preparation.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(call, ensure_ascii=False) + "\n")

    def trace(self, case_id: str) -> dict[str, Any] | None:
        path = self.traces / f"{case_id}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def finished_row(self, case_id: str) -> dict[str, str] | None:
        trace = self.trace(case_id)
        return trace["final_row"] if trace and trace["status"] == COMPLETE else None

    def calls(self) -> list[dict[str, Any]]:
        """Every model call of this run, including those of interrupted attempts."""
        calls = []
        preparation = self.folder / "preparation.jsonl"
        if preparation.is_file():
            calls += [json.loads(line) for line in preparation.read_text(encoding="utf-8").splitlines()]
        for case_id in self.info["cases"]:
            if trace := self.trace(case_id):
                for attempt in (*trace.get("earlier_attempts", []), trace):
                    calls += attempt["model_calls"]
        return calls

    @property
    def cost_usd(self) -> float:
        return sum(call["cost_usd"] for call in self.calls())


def _needed_groups(dataset: Dataset, case_ids: Sequence[str]) -> list[list[str]]:
    """The creative files that these cases can show to Claude."""
    needed = set()
    for case_id in case_ids:
        case = dataset.case(case_id)
        for item in (*case.deliveries, *case.peers):
            needed |= {file_hash(dataset.folder / file) for file in media_files(item.ad)}
    return [
        files
        for files in library.file_groups(dataset)
        if needed & {file_hash(dataset.folder / file) for file in files}
    ]


def prepare(run: Run, tools: Tools, report: Callable[[str], None]) -> None:
    """Make the missing transcripts and creative descriptions before the first case."""
    groups = _needed_groups(tools.dataset, run.info["cases"])
    try:
        for files in groups:
            if is_video(files[0]):
                transcribe(tools.dataset.folder, files[0])
    except (MediaError, OSError) as error:
        raise RunError(f"The videos cannot be prepared: {error}") from error
    problems = library.describe_all(tools.claude, tools.library, groups, report, run.record_preparation)
    if problems:
        raise RunError(f"{len(problems)} creative files have no description yet")


def run_cases(
    run: Run, tools: Tools, report: Callable[[str], None] = print, workers: int = WORKERS
) -> list[dict[str, str]]:
    """Run every unfinished case. Return all rows in the order of the request file."""
    case_ids = run.info["cases"]
    waiting = [case_id for case_id in case_ids if run.finished_row(case_id) is None]
    report(f"{run.id}: {len(case_ids) - len(waiting)} cases ready, {len(waiting)} to do")
    stop = threading.Event()
    problems: dict[str, str] = {}

    def work(case_id: str) -> str | None:
        """Return the reviewer's note for a finished case. Raise if it did not finish."""
        if stop.is_set():
            raise InterruptedError("not started")
        trace = Trace(case_id, run.id, run.traces)
        try:
            found, text = run_case(case_id, tools, trace)
            trace.finish(build_row(found, text))
        except BaseException as error:
            trace.fail(f"{type(error).__name__}: {error}")
            if isinstance(error, SpendLimitReached):
                stop.set()
            raise
        return review_note(found, text)

    notes = dict(run.info.get("needs_review", {}))
    failures = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        try:
            jobs = {pool.submit(work, case_id): case_id for case_id in waiting}
            for number, job in enumerate(as_completed(jobs), start=1):
                case_id, error = jobs[job], job.exception()
                if isinstance(error, InterruptedError):
                    problems[case_id] = str(error)
                    continue
                if error:
                    failures += 1
                    problems[case_id] = f"{type(error).__name__}: {error}"
                    report(f"[{number}/{len(waiting)}] {case_id} FAILED: {problems[case_id]}")
                    if failures >= MOST_FAILURES_IN_A_ROW:
                        stop.set()
                    continue
                failures = 0
                notes.pop(case_id, None)
                if note := job.result():
                    notes[case_id] = note
                report(f"[{number}/{len(waiting)}] {case_id} ready{f' (please review: {note})' if note else ''}")
        except KeyboardInterrupt:
            # The running calls are already paid for, so let them finish and record them.
            stop.set()
            report("Stopping after the running cases. Run the same command to continue.")
            pool.shutdown(wait=True, cancel_futures=True)
            run.save(status=STOPPED, needs_review=notes, cost_usd=run.cost_usd)
            raise
    run.save(needs_review=notes, cost_usd=run.cost_usd)
    if problems:
        run.save(status=STOPPED, problems=problems)
        first = next((text for text in problems.values() if text != "not started"), "not started")
        raise RunError(f"{len(problems)} of {len(case_ids)} cases are not finished. First problem: {first}")
    return [run.finished_row(case_id) for case_id in case_ids]


def review_note(found: Any, text: Any) -> str | None:
    """Say why a person should look at a finished case, if there is a reason."""
    notes = []
    if found.plan.held:
        notes.append("nothing funded, because the request could not be read reliably")
    if found.reading.unhandled:
        notes.append("a sentence of the request has no matching rule")
    if text.problem:
        notes.append("the text was made by code")
    for (ad_id, scope_id), item in found.inspections.items():
        if item.result is None:
            notes.append(f"the creative check of {ad_id} in {scope_id} {'failed' if item.problem else 'is unclear'}")
    return "; ".join(notes) or None


def run_all(
    case_ids: Sequence[str],
    dataset: Dataset,
    make_tools: Callable[[Run], Tools],
    output: Path | None,
    is_fresh: bool = False,
    report: Callable[[str], None] = print,
    workers: int = WORKERS,
    folder: Path | None = None,
) -> tuple[Run, list[dict[str, str]]]:
    """Prepare, run every case and write the CSV. It is written only when all cases are ready."""
    run = Run.open(case_ids, version(dataset.folder), is_fresh, folder)
    if run.was_resumed:
        report(f"Continuing {run.id}")
    tools = make_tools(run)
    try:
        prepare(run, tools, report)
        rows = run_cases(run, tools, report, workers)
    except RunError:
        run.save(status=STOPPED)
        raise
    requests = {case_id: dataset.request(case_id) for case_id in case_ids}
    write_csv(run.folder / "output.csv", rows, requests)
    if output:
        write_csv(output, rows, requests)
    run.save(status=DONE, finished_at=_now(), problems={})
    return run, rows
