"""Reviews a finished run and gives one verdict per case in `evaluation.md`."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import config  # noqa: E402
from agent.budget import SpendGuard, SpendLimitReached  # noqa: E402
from agent.claude import Claude, ClaudeError  # noqa: E402
from evaluation.checks import Plan, Problem, check_plan  # noqa: E402
from evaluation.records import Records, Row  # noqa: E402
from evaluation.review import Review, review  # noqa: E402

PASS, FAIL = "PASS", "FAIL"
WORKERS = 8
REPORT = Path(__file__).resolve().parent / "evaluation.md"


@dataclass
class Verdict:
    case_id: str
    problems: list[Problem]  # found by code
    review: Review | None = None  # None if only the code checks ran
    calls: list[Row] = field(default_factory=list)

    @property
    def result(self) -> str:
        """Any failed check fails the plan. So does a review that could not be completed."""
        if self.problems or (self.review and (self.review.confirmed or self.review.failure)):
            return FAIL
        return PASS

    @property
    def steps(self) -> list[str]:
        found = [item.step for item in self.problems]
        if self.review:
            found += [item["step"] for item in self.review.confirmed]
            if self.review.failure:
                found.append("evaluator")
        return list(dict.fromkeys(found))

    @property
    def reason(self) -> str:
        texts = [item.text for item in self.problems]
        if self.review:
            texts += [item["explanation"] for item in self.review.confirmed]
            if self.review.failure:
                texts.append(f"the review could not be completed: {self.review.failure}")
            if not texts:
                return self.review.reason
        return "; ".join(texts) or "All code checks pass."


def evaluate(
    row: Row, records: Records, trace: Row | None, claude: Claude | None
) -> Verdict:
    """Check one plan in code, then let Claude review it."""
    case = records.case(row["case_id"])
    brief = records.brief(case.request["campaign_id"])
    problems, deviation = check_plan(row, case, brief, trace)
    verdict = Verdict(case.id, problems)
    if claude:
        plan = Plan.read(row)
        verdict.review = review(
            claude, case, records.dataset, brief, plan, deviation, trace, verdict.calls.append
        )
    elif deviation:
        verdict.problems = [*problems, Problem("decision", "allocate", f"needs a review: {deviation}")]
    return verdict


def evaluate_all(
    rows: list[Row], records: Records, traces: Path | None, claude: Claude | None, workers: int = WORKERS
) -> list[Verdict]:
    """Evaluate every plan. Stop at the first problem with the API, because a verdict would be missing."""
    stop = threading.Event()

    def work(row: Row) -> Verdict:
        if stop.is_set():
            raise InterruptedError("not started")
        trace = None
        if traces:
            trace = json.loads((traces / f"{row['case_id']}.json").read_text(encoding="utf-8"))
        try:
            return evaluate(row, records, trace, claude)
        except (ClaudeError, SpendLimitReached):
            stop.set()
            raise

    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(work, row) for row in rows]
        errors = [error for job in jobs if (error := job.exception()) and not isinstance(error, InterruptedError)]
        if errors:
            raise errors[0]
        return [job.result() for job in jobs]


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def report(verdicts: list[Verdict], title: str) -> str:
    """Write the verdicts as Markdown."""
    counts = Counter(verdict.result for verdict in verdicts)
    steps = Counter(step for verdict in verdicts for step in verdict.steps)
    reviewed = any(verdict.review for verdict in verdicts)
    lines = [
        f"# Evaluation of {title}",
        "",
        f"{len(verdicts)} plans were evaluated: **{counts[PASS]} PASS** and **{counts[FAIL]} FAIL**.",
        "",
        "Each plan first goes through code checks that share no calculation with the agent:",
        "",
        "- **Evidence:** the right request and brief, only records of this case, nothing published after the cutoff.",
        "- **Reasoning:** every metric recalculated from the raw records, test arms, test cost.",
        "- **Decision:** budget, approved placements, caps, the secondary limit, and the best-first split.",
        "",
        "Claude then reviews the conditions, comparisons, creative claims and text. "
        "A serious problem counts only if it quotes real text and a second look confirms it."
        if reviewed
        else "Only the code checks were run.",
        "",
    ]
    if steps:
        lines += ["| Step that caused a failure | Plans |", "|---|---|"]
        lines += [f"| {step} | {count} |" for step, count in steps.most_common()] + [""]
    lines += ["| Case | Verdict | Reason | Steps concerned |", "|---|---|---|---|"]
    for verdict in verdicts:
        lines.append(
            f"| {verdict.case_id} | {verdict.result} | {_cell(verdict.reason)} | {', '.join(verdict.steps) or '–'} |"
        )
    notes = [verdict for verdict in verdicts if verdict.review and (verdict.review.weak or verdict.review.rejected)]
    if notes:
        lines += ["", "## Remarks that did not change a verdict", ""]
        for verdict in notes:
            lines += [f"- **{verdict.case_id}:** {_cell(item['explanation'])}" for item in verdict.review.weak]
            lines += [
                f"- **{verdict.case_id}:** reported but not confirmed: {_cell(item['explanation'])} "
                f"Second look: {_cell(item['second_look'])}"
                for item in verdict.review.rejected
            ]
    return "\n".join(lines) + "\n"


def latest_run(case_ids: set[str]) -> Path:
    """Find the newest finished run that covers exactly these cases."""
    for path in sorted(config.RUNS_DIR.glob("*/run.json"), reverse=True):
        info = json.loads(path.read_text(encoding="utf-8"))
        if info["status"] == "done" and set(info["cases"]) == case_ids:
            return path.parent
    raise FileNotFoundError("No finished run was found. Run code/main.py first, or give --plans and --traces.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate a finished run. Without options, the scored run.")
    parser.add_argument("--dataset", type=Path, default=config.Paths.dataset)
    parser.add_argument("--plans", type=Path, help="the CSV to evaluate")
    parser.add_argument("--traces", type=Path, help="the traces that belong to it")
    parser.add_argument("--samples", action="store_true", help="evaluate the sample requests")
    parser.add_argument("--case", action="append", metavar="ID", help="evaluate only this case (repeatable)")
    parser.add_argument("--code-only", action="store_true", help="run the free checks only")
    parser.add_argument("--max-cost", type=float, metavar="USD", help="stop before this review costs more than this")
    parser.add_argument("--workers", type=int, default=WORKERS)
    parser.add_argument("--report", type=Path, help="where to write the verdicts")
    args = parser.parse_args()

    records = Records(args.dataset.resolve())
    expected = set(records.samples if args.samples else records.scored)
    plans, traces = args.plans, args.traces
    if plans is None:
        run = latest_run(expected)
        plans, traces = run / "output.csv", run / "traces"
    with plans.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    if args.case:
        rows = [row for row in rows if row["case_id"] in args.case]
    elif {row["case_id"] for row in rows} != expected:
        print("The plans do not cover the requests exactly.", file=sys.stderr)
        return 1

    guard = SpendGuard()
    if args.max_cost is not None:
        guard.limit_usd = min(guard.limit_usd, guard.spent_usd + args.max_cost)
    try:
        verdicts = evaluate_all(rows, records, traces, None if args.code_only else Claude(guard), args.workers)
    except (ClaudeError, SpendLimitReached) as error:
        print(f"Stopped: {error}\nRun the same command again. Finished reviews are not paid for twice.", file=sys.stderr)
        return 1

    target = args.report or (REPORT if not (args.case or args.samples or args.plans) else None)
    text = report(verdicts, f"{len(rows)} {'sample' if args.samples else 'scored'} plans")
    if target:
        target.write_text(text, encoding="utf-8")
        details = [asdict(verdict) | {"result": verdict.result} for verdict in verdicts]
        (config.WORK_DIR / "evaluations").mkdir(parents=True, exist_ok=True)
        name = f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.json"
        (config.WORK_DIR / "evaluations" / name).write_text(json.dumps(details, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Verdicts: {target}")
    else:
        print(text)
    counts = Counter(verdict.result for verdict in verdicts)
    cost = sum(call["cost_usd"] for verdict in verdicts for call in verdict.calls)
    print(f"{counts[PASS]} PASS, {counts[FAIL]} FAIL. This review cost ${cost:.2f}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
