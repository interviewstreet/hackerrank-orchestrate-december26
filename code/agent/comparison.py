"""The `get_comparison` tool: what a finished test compared, and what it can prove.

Code finds what differed between the arms and adds up raw counts. Claude only reads the
free-text design notes, and every problem it reports must quote them.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path
from typing import Any

from . import config
from .claude import BAD_ANSWER, Claude, ClaudeError, Recorder
from .data import Case, DatasetError, Delivery, Row
from .media import served_window, video_length
from .performance import CONFIRMED, PENDING, Count, Rate, Result, meets, primary_value

FAIR = "fair"
NOT_FAIR = "not_fair"
UNCLEAR = "unclear"


@dataclass(frozen=True)
class Change:
    """One thing that differed between the arms, as the files show it."""

    element: str  # caption, button, media or playback window
    before: str
    after: str


@dataclass(frozen=True)
class Arm:
    arm_id: str
    ad_id: str
    batches: tuple[Result, ...]

    @property
    def in_one_placement(self) -> bool:
        return len({row.scope_id for row in self.batches}) == 1


@dataclass(frozen=True)
class Comparison:
    """A finished test. `changes` is relative to the first arm."""

    comparison_id: str
    arms: tuple[Arm, ...]
    changes: tuple[Change, ...]
    notes: dict[str, tuple[str, ...]]  # kind of note -> its different sentences or texts

    @property
    def is_settled(self) -> bool:
        return all(
            row.outcome.status == CONFIRMED and row.secondary.status == CONFIRMED
            for arm in self.arms
            for row in arm.batches
        )

    @property
    def has_batches(self) -> bool:
        return any(len(arm.batches) > 1 for arm in self.arms)


@dataclass(frozen=True)
class Problem:
    quote: str
    why: str


@dataclass(frozen=True)
class Fairness:
    """Claude's reading of the design notes."""

    result: str
    problems: tuple[Problem, ...] = ()
    other_changes: tuple[Problem, ...] = ()  # differences that only the notes mention


def _window_text(delivery: Delivery, dataset: Path) -> str | None:
    path = delivery.ad["media_path"].splitlines()[0] if delivery.ad["media_path"] else ""
    if not path.endswith(".mp4"):
        return None
    window = served_window(delivery, video_length(dataset / path))
    return f"{window.start_s:g} s to {window.end_s:g} s of the original file"


def find_changes(first: Delivery, second: Delivery, dataset: Path) -> list[Change]:
    """Compare what viewers got in two deliveries."""
    changes = []
    for element, column in (("caption", "ad_copy"), ("button", "cta"), ("media", "media_path")):
        before, after = first.ad[column] or "", second.ad[column] or ""
        if before != after:
            changes.append(Change(element, before or "none", after or "none"))
    if first.ad["media_path"] == second.ad["media_path"]:
        before, after = _window_text(first, dataset), _window_text(second, dataset)
        if before != after:
            changes.append(Change("playback window", before or "none", after or "none"))
    return changes


def get_comparison(case: Case, results: Sequence[Result], dataset: Path) -> Comparison | None:
    """Agent tool: the finished test behind a request, or None if it has none."""
    tested = [item for item in case.deliveries if item.tests]
    if not tested:
        return None
    if len({test["comparison_id"] for item in tested for test in item.tests}) > 1:
        raise DatasetError(f"{case.id} has more than one finished test")
    by_id = {row.delivery_id: row for row in results}

    arms: dict[str, list[Delivery]] = {}
    for item in sorted(tested, key=lambda item: (item.tests[0]["arm_id"], item.id)):
        arms.setdefault(item.tests[0]["arm_id"], []).append(item)
    if len(arms) < 2:
        raise DatasetError(f"{case.id} has a test with only one known arm")
    for arm_id, items in arms.items():
        if len({item.ad["ad_id"] for item in items}) > 1:
            raise DatasetError(f"{case.id}: {arm_id} mixes several ads")

    # An arm is one treatment, so its batches must have shown the same thing.
    for items in arms.values():
        if any(find_changes(items[0], other, dataset) for other in items[1:]):
            raise DatasetError(f"{case.id}: the batches of one arm differ")
    control, *others = arms.values()
    changes = [change for items in others for change in find_changes(control[0], items[0], dataset)]

    notes = {
        name: tuple(dict.fromkeys(item.tests[0][name] for items in arms.values() for item in items))
        for name in ("assignment_method", "changed_element", "held_fixed")
    }
    return Comparison(
        comparison_id=tested[0].tests[0]["comparison_id"],
        arms=tuple(
            Arm(arm_id, items[0].ad["ad_id"], tuple(by_id[item.id] for item in items))
            for arm_id, items in arms.items()
        ),
        changes=tuple(dict.fromkeys(changes)),
        notes=notes,
    )


# --- Reading the design notes ---

TEXT: dict[str, Any] = {"type": "string"}


def _quoted() -> dict[str, Any]:
    entry = {
        "type": "object",
        "properties": {"quote": TEXT, "why": TEXT},
        "required": ["quote", "why"],
        "additionalProperties": False,
    }
    return {"type": "array", "items": entry}


SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "problems": _quoted(),
        "result": {"type": "string", "enum": [FAIR, NOT_FAIR, UNCLEAR]},
        "other_changes": _quoted(),
    },
    "required": ["problems", "result", "other_changes"],
    "additionalProperties": False,
}


def fairness_content(test: Comparison) -> str:
    """Build the message. It holds no results, so they cannot influence the judgement."""

    def safe(text: str) -> str:
        return text.replace("</", "< /")

    lines = ["Facts found by code:"]
    for arm in test.arms:
        places = "the same placement" if arm.in_one_placement else "different placement records"
        batches = "1 batch" if len(arm.batches) == 1 else f"{len(arm.batches)} batches, recorded in {places}"
        lines.append(f"- {arm.arm_id} ran {arm.ad_id} in {batches}.")
    for change in test.changes:
        lines.append(f"- Different {change.element}: <from>{safe(change.before)}</from> <to>{safe(change.after)}</to>")
    for name, texts in test.notes.items():
        lines.append("")
        lines += [f'<note kind="{name}">{safe(text)}</note>' for text in texts]
    return "\n".join(lines)


def read_fairness(answer: Mapping[str, Any], test: Comparison) -> Fairness:
    """Check the quotes, and that the result follows from the problems."""
    texts = [text for group in test.notes.values() for text in group]
    for item in (*answer["problems"], *answer["other_changes"]):
        if not item["quote"].strip() or not any(item["quote"] in text for text in texts):
            raise ClaudeError(BAD_ANSWER, f"This quote is not in the notes, word for word: {item['quote']!r}")
    if (answer["result"] == FAIR) == bool(answer["problems"]):
        raise ClaudeError(BAD_ANSWER, "A fair test has no problems, and any other result needs at least one")
    return Fairness(
        answer["result"],
        tuple(Problem(**item) for item in answer["problems"]),
        tuple(Problem(**item) for item in answer["other_changes"]),
    )


def judge_fairness(claude: Claude, case: Case, test: Comparison, record: Recorder) -> Fairness:
    """Ask Claude to read the design notes. A wrong answer gets one correction, then counts as unclear."""
    system = (config.PROMPTS_DIR / "comparison_fairness.md").read_text(encoding="utf-8")
    content = [fairness_content(test)]
    problem = ""
    for _ in range(2):
        try:
            answer = claude.ask(f"judge test {case.id}", system, content, SCHEMA, record, max_tokens=3_000)
            return read_fairness(answer, test)
        except ClaudeError as error:
            if error.is_temporary:
                raise
            problem = str(error)
            content = [content[0], f"A check in code rejected an earlier answer: {problem}\nGive a corrected answer."]
    return Fairness(UNCLEAR, (Problem("", problem),))


# --- Adding up batches ---


def combine(batches: Sequence[Result], request: Row, unit_value: Fraction | None = None) -> Result:
    """Add up the raw counts of several batches, then calculate the metrics once."""
    first = batches[0]
    if len(batches) == 1:
        return first
    if len({(row.ad_id, row.scope_id) for row in batches}) > 1:
        raise DatasetError("Only batches of one ad in one placement can be combined")
    if len({(row.secondary.metric, row.secondary.window_days) for row in batches}) > 1:
        raise DatasetError("Batches with different measurement windows cannot be combined")

    def status(items: Sequence[Count | Rate]) -> str:
        found = [item.status for item in items]
        return next((name for name in found if name != CONFIRMED), CONFIRMED)

    def total(items: Sequence[Count | Rate], name: str) -> int | None:
        return sum(getattr(item, name) for item in items) if status(items) == CONFIRMED else None

    def joined(values: Sequence[str | None]) -> str | None:
        return " + ".join(value for value in values if value) or None

    spend = sum(Fraction(str(row.spend_usd)) for row in batches)
    outcomes = [row.outcome for row in batches]
    outcome = replace(
        first.outcome,
        value=total(outcomes, "value"),
        status=status(outcomes),
        source_id=joined([item.source_id for item in outcomes]),
        settles_on=max((item.settles_on for item in outcomes if item.settles_on), default=None),
    )
    rates = [row.secondary for row in batches]
    secondary = replace(
        first.secondary,
        numerator=total(rates, "numerator"),
        denominator=total(rates, "denominator"),
        status=status(rates),
        source_id=joined([item.source_id for item in rates]),
        settles_on=max((item.settles_on for item in rates if item.settles_on), default=None),
        meets_limit=None,
    )
    if secondary.status == CONFIRMED:
        passed = meets(secondary.percent, request["secondary_operator"], request["secondary_limit_pct"])
        secondary = replace(secondary, meets_limit=passed)
    value = None
    if outcome.status == CONFIRMED:
        incentive = Fraction(request["incentive_cost_usd"] or 0)
        if unit_value is None and request["outcome_value_usd"]:
            unit_value = Fraction(request["outcome_value_usd"])
        value = primary_value(request["objective"], outcome.value, float(spend), unit_value, incentive)
    return replace(
        first,
        delivery_id=" + ".join(row.delivery_id for row in batches),
        spend_usd=float(spend),
        impressions=sum(row.impressions for row in batches),
        clicks=sum(row.clicks for row in batches),
        steps=[],
        unsigned_counts=[],
        outcome=outcome,
        primary_value=value,
        primary_status=CONFIRMED if value is not None else outcome.status,
        secondary=secondary,
        other_rates=[],
        ignored=[item for row in batches for item in row.ignored],
    )


def combined_results(
    results: Sequence[Result],
    test: Comparison | None,
    fairness: Fairness | None,
    request: Row,
    unit_values: Mapping[str, Fraction] | None = None,
) -> list[Result]:
    """Replace the batches of a fair test by their total. All other results stay as they are.

    If the test is not fair, its batches stay separate, and `allocate` does not fund them.
    """
    if test is None or fairness is None or fairness.result != FAIR:
        return list(results)
    merged: dict[str, Result] = {}
    dropped: set[str] = set()
    for arm in test.arms:
        if len(arm.batches) > 1 and arm.in_one_placement:
            merged[arm.batches[0].delivery_id] = combine(
                arm.batches, request, (unit_values or {}).get(arm.ad_id)
            )
            dropped |= {row.delivery_id for row in arm.batches[1:]}
    return [merged.get(row.delivery_id, row) for row in results if row.delivery_id not in dropped]


def test_status(test: Comparison, fairness: Fairness) -> str:
    """Say in one word what the test can be used for: pending, not_fair, unclear or fair."""
    if not test.is_settled:
        return PENDING
    # A batch from another placement is outside the test, whatever the notes say.
    if fairness.result == FAIR and not all(arm.in_one_placement for arm in test.arms):
        return NOT_FAIR
    return fairness.result


def isolates_one_change(test: Comparison, fairness: Fairness) -> bool:
    """True if a fair and settled test changed one element of the ad. Only then can that element get the credit.

    Different media count as one element here, although a new image can change several things.
    """
    return test_status(test, fairness) == FAIR and len(test.changes) == 1 and not fairness.other_changes


# --- The same ad in different places ---

DIMENSIONS = ("country", "region", "audience", "platform", "channel", "device", "os", "language", "age_band")


@dataclass(frozen=True)
class Breakdown:
    """One ad in several approved placements, best result first."""

    ad_id: str
    differs_in: tuple[str, ...]
    rows: tuple[Result, ...]

    @property
    def isolates_one_dimension(self) -> bool:
        return len(self.differs_in) == 1


def get_breakdowns(results: Sequence[Result]) -> list[Breakdown]:
    """Agent tool: compare where the same ad ran. If several things differ, only the whole combination counts."""
    by_ad: dict[str, list[Result]] = {}
    for row in results:
        if row.can_be_funded:
            by_ad.setdefault(row.ad_id, []).append(row)
    found = []
    for ad_id, rows in sorted(by_ad.items()):
        if len({row.scope_id for row in rows}) < 2:
            continue
        differs = tuple(name for name in DIMENSIONS if len({row.scope[name] for row in rows}) > 1)
        lower_is_better = rows[0].primary_name == "cost_per_outcome"

        def rank(row: Result) -> tuple:
            if row.primary_value is None:
                return (1, 0, row.scope_id)
            return (0, row.primary_value if lower_is_better else -row.primary_value, row.scope_id)

        found.append(Breakdown(ad_id, differs, tuple(sorted(rows, key=rank))))
    return found
