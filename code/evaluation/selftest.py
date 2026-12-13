"""Tests the reviewer: it must pass good plans and catch plans that were broken on purpose.

The good plans are the worked plans of the sample requests. Each broken plan has one
error that the code checks cannot see. This calls Claude and costs money.
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import config  # noqa: E402
from agent.budget import SpendGuard, SpendLimitReached  # noqa: E402
from agent.claude import Claude, ClaudeError  # noqa: E402
from evaluation.main import FAIL, PASS, evaluate_all  # noqa: E402
from evaluation.records import Records, Row  # noqa: E402


@dataclass(frozen=True)
class Break:
    """Replace one text in one column of a worked plan."""

    kind: str
    case_id: str
    column: str
    old: str
    new: str


BREAKS = (
    Break(
        "credits one element of a test that changed two", "case_32", "comparisons_json",
        "Both the flavor and cup count changed.", "The single cup caused the lift, so cup count is proven.",
    ),
    Break(
        "uses a peer result that is not comparable", "case_33", "rationale",
        "but it also ran with a first-order discount in a separate flight.",
        "and its cost per order is a fair target for this client.",
    ),
    Break(
        "describes a scene that is not in the video", "case_34", "creative_recommendations_json",
        "Open on the pickup-time selector.", "Open on the barista who pours latte art at this point.",
    ),
    Break(
        "treats a pending result as a pass", "case_13", "rationale",
        "Revisit ad_56 once its Jan 20 report lands if it meets the 15% cap.",
        "Ad_56 already meets the 15% cap, so it only waits for more budget.",
    ),
    Break(
        "counts an early step as the outcome", "case_05", "rationale",
        "Count confirmed gift claims. Scans show interest.",
        "Count scans, because each scan is a confirmed gift claim.",
    ),
    Break(
        "says that a test fits when it does not", "case_637", "rationale",
        "Defer the test because its two arms cost $20 more than the balance after rollout.",
        "Run the test now, because the balance after rollout pays for both arms.",
    ),
    Break(
        "changes several things in one proposed test", "case_30", "comparisons_json",
        '"varied":["starter-test instruction"]', '"varied":["starter-test instruction","video","button","audience"]',
    ),
    Break(
        "leaves the main question unanswered", "case_28", "rationale",
        " A second substitution would put either at 9.52%, above the 9% limit.", "",
    ),
    Break(
        "gives a wrong reason for an ad without money", "case_35", "rationale",
        "Ad_75 is cheaper at $3 but has a zero cap.", "Ad_75 costs more and fails the no-show limit.",
    ),
    Break(
        "misreads a caption", "case_17", "rationale",
        "The generic nearby-parlour ad works in Parbhani",
        "The ad that names the Panchvati parlour works in Parbhani",
    ),
)  # fmt: skip


def broken_rows(rows: dict[str, Row]) -> list[Row]:
    broken = []
    for item in BREAKS:
        row = dict(rows[item.case_id])
        if row[item.column].count(item.old) != 1:
            raise ValueError(f"{item.case_id}: the text to replace was not found once: {item.old!r}")
        row[item.column] = row[item.column].replace(item.old, item.new)
        broken.append(row)
    return broken


def main() -> int:
    parser = argparse.ArgumentParser(description="Test the reviewer on good and broken plans. This costs money.")
    parser.add_argument("--max-cost", type=float, required=True, metavar="USD")
    args = parser.parse_args()
    records = Records(config.Paths.dataset)
    with (config.Paths.dataset / "sample_output.csv").open(encoding="utf-8", newline="") as source:
        good = list(csv.DictReader(source))
    guard = SpendGuard()
    start = guard.spent_usd
    guard.limit_usd = min(guard.limit_usd, start + args.max_cost)
    claude = Claude(guard)
    try:
        caught = evaluate_all(broken_rows({row["case_id"]: row for row in good}), records, None, claude)
        passed = evaluate_all(good, records, None, claude)
    except (ClaudeError, SpendLimitReached) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    for item, verdict in zip(BREAKS, caught):
        print(f"{'caught' if verdict.result == FAIL else 'MISSED'}: {item.kind} ({item.case_id}): {verdict.reason}")
    for verdict in passed:
        if verdict.result != PASS:
            print(f"good plan failed: {verdict.case_id}: {verdict.reason}")
    print(f"Broken plans caught: {sum(verdict.result == FAIL for verdict in caught)} of {len(caught)}")
    print(f"Good plans passed: {sum(verdict.result == PASS for verdict in passed)} of {len(passed)}")
    print(f"Cost: ${guard.spent_usd - start:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
