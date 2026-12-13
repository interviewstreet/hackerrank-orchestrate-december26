"""Writes `usage_report.md`: the model calls, tokens and costs behind the submitted plans.

Everything comes from recorded calls. Nothing is estimated and no API call is made.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import config  # noqa: E402

Call = dict[str, Any]
REPORT = Path(__file__).resolve().parent / "usage_report.md"
STEPS = {
    "describe": "Describe the creatives (once per file)",
    "read": "Read the request",
    "judge": "Judge a finished test",
    "check": "Check a creative against placement rules",
    "write": "Write the plan text",
    "review": "Evaluator: review a plan",
    "confirm": "Evaluator: second look at a problem",
}


@dataclass
class Total:
    calls: int = 0
    input: int = 0
    cache_write: int = 0
    cache_read: int = 0
    output: int = 0
    cost_usd: float = 0.0
    models: set[str] = field(default_factory=set)

    @property
    def all_input(self) -> int:
        return self.input + self.cache_write + self.cache_read

    @property
    def tokens(self) -> int:
        return self.all_input + self.output

    def add(self, call: Call) -> None:
        self.calls += 1
        for use in call.get("usage", []):
            self.models.add(use["model"])
            self.input += use["input_tokens"]
            self.cache_write += use["cache_write_tokens"]
            self.cache_read += use["cache_read_tokens"]
            self.output += use["output_tokens"]
            self.cost_usd += use["cost_usd"]


def total(calls: Iterable[Call]) -> Total:
    result = Total()
    for call in calls:
        result.add(call)
    return result


def by_model(calls: Iterable[Call]) -> dict[str, Total]:
    """One total per model that used tokens. A call that fell back to another model counts for both."""
    models: dict[str, Total] = defaultdict(Total)
    for call in calls:
        uses: dict[str, list[Call]] = defaultdict(list)
        for use in call.get("usage", []):
            uses[use["model"]].append(use)
        for model, items in uses.items():
            models[model].add({"usage": items})
    return dict(sorted(models.items()))


def by_step(calls: Iterable[Call]) -> dict[str, Total]:
    steps: dict[str, Total] = defaultdict(Total)
    for call in calls:
        steps[call["label"].split()[0]].add(call)
    order = list(STEPS)
    return dict(sorted(steps.items(), key=lambda item: order.index(item[0]) if item[0] in order else len(order)))


HEAD = (
    "| {} | Calls | Input tokens | of which cached reads | Output tokens | Total tokens | Cost |\n"
    "|---|---|---|---|---|---|---|"
)


def _line(name: str, item: Total) -> str:
    return (
        f"| {name} | {item.calls:,} | {item.all_input:,} | {item.cache_read:,} | {item.output:,} "
        f"| {item.tokens:,} | ${item.cost_usd:.2f} |"
    )


def read_descriptions(runs: Path) -> list[Call]:
    """The calls that described the creative files, from the newest run that made them, with any retries."""
    newest = max(runs.glob("*/preparation.jsonl"), key=lambda path: path.parent.name)
    return [json.loads(line) for line in newest.read_text(encoding="utf-8").splitlines()]


def report(run: dict[str, Any], cases: int, agent: list[Call], descriptions: list[Call], evaluator: list[Call]) -> str:
    plans = total([*agent, *descriptions])
    new = [call for call in agent if not call.get("reused")]
    lines = [
        "# Token usage and cost",
        "",
        f"Run `{run['run_id']}` produced the submitted `output.csv` with {cases} requests.",
        "",
        "- **Provider:** Anthropic (Claude API)",
        f"- **Models that answered:** {', '.join(f'`{name}`' for name in by_model([*agent, *descriptions, *evaluator]))}",
        f"- **Effort:** {config.EFFORT}",
        "",
        "## All model work behind the submitted plans",
        "",
        HEAD.format("Step"),
        *(_line(STEPS.get(name, name), item) for name, item in by_step([*descriptions, *agent]).items()),
        _line("**Total**", plans),
        "",
        "| Average per request | |",
        "|---|---|",
        f"| Model calls | {plans.calls / cases:.2f} |",
        f"| Input tokens | {plans.all_input / cases:,.0f} |",
        f"| Output tokens | {plans.output / cases:,.0f} |",
        f"| Total tokens | {plans.tokens / cases:,.0f} |",
        f"| Cost | ${plans.cost_usd / cases:.4f} |",
        "",
        "## New and reused answers",
        "",
        "The agent saves every answer. If the question is exactly the same, a later run reuses the saved answer. "
        "The final run followed corrections of the code, so it asked only the questions that had changed. "
        "The table above counts the original tokens and cost of every answer, new or reused.",
        "",
        HEAD.format("Calls of the agent in the final run"),
        _line("New, paid in this run", total(new)),
        _line("Reused, paid in an earlier run", total([call for call in agent if call.get("reused")])),
        "",
        "## Per model",
        "",
        HEAD.format("Model (plans)"),
        *(_line(f"`{name}`", item) for name, item in by_model([*agent, *descriptions]).items()),
        "",
        "## Evaluator",
        "",
        "The evaluator is not part of producing `output.csv`, so it is listed separately.",
        "",
        HEAD.format("Step"),
        *(_line(STEPS.get(name, name), item) for name, item in by_step(evaluator).items()),
        _line("**Total**", total(evaluator)),
        "",
        f"The evaluator cost ${total(evaluator).cost_usd / cases:.4f} per request.",
        "",
        "## How the numbers are calculated",
        "",
        "- Tokens come from the `usage` field of each API response. Input tokens include cached tokens. "
        "Output tokens include the model's thinking.",
        "- Costs use Anthropic's published prices for `claude-opus-5-5` per million tokens: "
        "$4.00 input, $5.00 cache write, $0.20 cache read, $20.00 output. The invoice can differ slightly.",
        "- A saved answer that two requests share is counted for each of them.",
        "- Development trials and earlier versions of the plans are not included.",
        "- Speech in videos was transcribed on the local computer with whisper.cpp, without API cost.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True, help="folder of the run that wrote output.csv")
    parser.add_argument("--evaluation", type=Path, required=True, help="details file of its evaluation")
    parser.add_argument("--report", type=Path, default=REPORT)
    options = parser.parse_args()

    run = json.loads((options.run / "run.json").read_text(encoding="utf-8"))
    agent: list[Call] = []
    for case_id in run["cases"]:
        trace = json.loads((options.run / "traces" / f"{case_id}.json").read_text(encoding="utf-8"))
        for attempt in (*trace.get("earlier_attempts", []), trace):
            agent += attempt["model_calls"]
    verdicts = json.loads(options.evaluation.read_text(encoding="utf-8"))
    evaluator = [call for verdict in verdicts for call in verdict["calls"]]
    text = report(run, len(run["cases"]), agent, read_descriptions(options.run.parent), evaluator)
    options.report.write_text(text, encoding="utf-8")
    print("Report:", options.report)


if __name__ == "__main__":
    main()
