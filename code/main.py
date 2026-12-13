"""Command line entry point for the campaign agent."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from agent import config, fingerprint, library, runner
from agent.briefs import Briefs
from agent.budget import SpendGuard, SpendLimitReached
from agent.claude import Claude, ClaudeError
from agent.data import Dataset, DatasetError
from agent.output import OutputError, check_file
from agent.pipeline import Tools


def check_setup(paths: config.Paths) -> bool:
    """Report whether the key, dataset and spending limit are ready."""
    key_found = config.api_key() is not None
    print("API key:", "key found" if key_found else "key missing")

    if not paths.dataset.is_dir():
        print("Dataset: folder not found:", paths.dataset)
        return False
    changed = fingerprint.changed_files(paths.dataset)
    print("Dataset:", f"changed files: {', '.join(changed)}" if changed else "unchanged")

    guard = SpendGuard()
    print(f"API spending: ${guard.spent_usd:.2f} of ${guard.limit_usd:.2f}")
    return key_found and not changed


def describe_creatives(paths: config.Paths, limit: int | None) -> bool:
    """Describe every creative file that has no saved description yet. This costs money."""
    dataset = Dataset(paths.dataset)
    guard = SpendGuard()
    groups = library.file_groups(dataset)[:limit]
    problems = library.describe_all(Claude(guard), library.Library(paths.dataset), groups)
    print(f"Finished with {len(problems)} problems. API spending: ${guard.spent_usd:.2f} of ${guard.limit_usd:.2f}")
    return not problems


def run_agent(
    paths: config.Paths, chosen: list[str] | None, use_samples: bool, is_fresh: bool, output: Path | None, workers: int,
    max_cost: float | None,
) -> bool:
    """Run the agent. Only the full scored run writes `output.csv` without being asked."""
    dataset = Dataset(paths.dataset)
    if paths.dataset == config.Paths.dataset and (changed := fingerprint.changed_files(paths.dataset)):
        print("The dataset changed:", ", ".join(changed))
        return False
    case_ids = chosen or list(dataset.samples if use_samples else dataset.scored)
    if output is None and not chosen and not use_samples:
        output = paths.output

    guard = SpendGuard()
    if max_cost is not None:
        guard.limit_usd = min(guard.limit_usd, guard.spent_usd + max_cost)

    def make_tools(run: runner.Run) -> Tools:
        """A fresh run keeps its own answers, so all of its costs are its own."""
        answers = run.folder / "answers" if is_fresh else config.ANSWERS_DIR
        descriptions = run.folder / "descriptions" if is_fresh else config.DESCRIPTIONS_DIR
        return Tools(
            dataset,
            Briefs(paths.dataset),
            library.Library(paths.dataset, descriptions),
            Claude(guard, answers=answers),
        )

    run, rows = runner.run_all(case_ids, dataset, make_tools, output, is_fresh, workers=workers)
    for row in rows if chosen else ():
        print(json.dumps(row, ensure_ascii=False, indent=1))
    print(f"Finished {len(rows)} cases. This run cost ${run.cost_usd:.2f}. Traces: {run.traces}")
    if output:
        print("Plans:", output)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Recommend campaign budgets. Without options, it answers every scored request and writes output.csv."
    )
    parser.add_argument("--dataset", type=Path, default=config.Paths.dataset, help="input folder")
    parser.add_argument("--case", action="append", metavar="ID", help="run only this case and print it (repeatable)")
    parser.add_argument("--samples", action="store_true", help="run the sample requests instead of the scored ones")
    parser.add_argument("--fresh", action="store_true", help="do not reuse answers or descriptions from earlier runs")
    parser.add_argument("--output", type=Path, help="where to write the plans")
    parser.add_argument("--workers", type=int, default=runner.WORKERS, help="how many cases run at once")
    parser.add_argument("--max-cost", type=float, metavar="USD", help="stop before this run costs more than this")
    parser.add_argument("--check-setup", action="store_true", help="check the setup without API calls")
    parser.add_argument("--check-output", type=Path, metavar="CSV", help="check the format of a finished file")
    parser.add_argument("--describe-creatives", action="store_true", help="describe all creative files (paid)")
    parser.add_argument("--limit", type=int, help="describe only the first files, for a trial")
    args = parser.parse_args()
    paths = config.Paths(dataset=args.dataset.resolve())

    try:
        if args.check_setup:
            return 0 if check_setup(paths) else 1
        if args.check_output:
            dataset = Dataset(paths.dataset)
            errors = check_file(args.check_output, dataset.samples if args.samples else dataset.scored)
            print("\n".join(errors) or "The format is correct")
            return 1 if errors else 0
        if args.describe_creatives:
            return 0 if describe_creatives(paths, args.limit) else 1
        done = run_agent(paths, args.case, args.samples, args.fresh, args.output, args.workers, args.max_cost)
        return 0 if done else 1
    except (runner.RunError, OutputError, DatasetError, ClaudeError, SpendLimitReached) as error:
        print(f"Stopped: {error}\nRun the same command again to continue.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
