"""The `inspect_creative` tool: decides which ads may run in their placements.

Each ad with conditions is checked once. If the budget would change with the opposite
answer, Claude looks again. If the two looks disagree, a third one decides.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from .allocation import Placement, allocate
from .claude import Claude, ClaudeError, Recorder
from .creative import UNCLEAR, Verdict, check_creative, passes
from .data import Case, Delivery
from .media import MediaError, served_window, video_length
from .performance import Result
from .reader import Reading

LOOKS = 2


@dataclass
class Inspection:
    """What Claude saw for one ad in one placement."""

    ad_id: str
    scope_id: str
    looks: list[list[Verdict]] = field(default_factory=list)
    problem: str | None = None

    @property
    def verdicts(self) -> list[Verdict]:
        """Combine the looks. The majority decides. Without one, the condition is unclear."""
        combined = []
        for same in zip(*self.looks):
            result, count = Counter(item.result for item in same).most_common(1)[0]
            chosen = next(item for item in same if item.result == result)
            if 2 * count <= len(same):
                seen = ", then ".join(item.result for item in same)
                chosen = Verdict(chosen.condition, UNCLEAR, f"The looks disagree: {seen}.", chosen.evidence)
            combined.append(chosen)
        return combined

    @property
    def needs_a_look(self) -> bool:
        """True until two looks agree, or a third one was taken."""
        disagree = any(len({item.result for item in same}) > 1 for same in zip(*self.looks))
        return self.problem is None and len(self.looks) < (LOOKS + 1 if disagree else LOOKS)

    @property
    def result(self) -> bool | None:
        """True if every condition is met, False if one fails, None if it is unclear."""
        return None if self.problem or not self.looks else passes(self.verdicts)


def _delivery(case: Case, dataset: Path, placement: Placement) -> Delivery:
    """Find the delivery that shows what ran. Several batches must have shown the same thing."""
    same = [item for item in case.deliveries if (item.ad["ad_id"], item.scope["scope_id"]) == placement]
    path = dataset / same[0].ad["media_path"].splitlines()[0] if same[0].ad["media_path"] else None
    if path and path.suffix == ".mp4" and len(same) > 1:
        length = video_length(path)
        if len({served_window(item, length) for item in same}) > 1:
            raise MediaError(f"{placement[0]} played different parts of its video in {placement[1]}")
    return same[0]


def _rivals(
    case: Case, place: Placement, fundable: set[Placement], conditions: dict[Placement, list]
) -> list[dict]:
    """Return the other ads that must meet the same conditions, in any region.

    An ad with the same caption is left out: its caption cannot tell the two ads apart.
    """
    ads = {delivery.ad["ad_id"]: delivery.ad for delivery in case.deliveries}
    quotes = {item.quote for item in conditions[place]}
    same_rule = {
        ad_id
        for ad_id, scope_id in fundable
        if {item.quote for item in conditions.get((ad_id, scope_id), [])} == quotes
    }
    own = ads[place[0]]["ad_copy"]
    return [ads[ad_id] for ad_id in sorted(same_rule - {place[0]}) if ads[ad_id]["ad_copy"] != own]


def inspect_creatives(
    claude: Claude, case: Case, dataset: Path, results: Sequence[Result], reading: Reading, record: Recorder
) -> dict[Placement, Inspection]:
    """Check every fundable ad that has conditions. Return one inspection per placement."""
    fundable = {(row.ad_id, row.scope_id) for row in results if row.can_be_funded}
    found = {place: Inspection(*place) for place in reading.conditions if place in fundable}

    def look(place: Placement) -> None:
        item = found[place]
        rivals = _rivals(case, place, fundable, reading.conditions)
        try:
            item.looks.append(
                check_creative(
                    claude,
                    dataset,
                    _delivery(case, dataset, place),
                    reading.conditions[place],
                    record,
                    reading.crops.get(place),
                    look=len(item.looks) + 1,
                    others=rivals,
                )
            )
        except ClaudeError as error:
            if error.is_temporary:
                raise
            item.problem = str(error)
        except MediaError as error:
            item.problem = str(error)

    def amounts(changed: Placement | None = None) -> dict:
        answers = {place: item.result for place, item in found.items()}
        if changed:
            answers[changed] = answers[changed] is not True
        return allocate(case.request, results, reading.rules, answers).amounts

    for place in found:
        look(place)
    # A second look can change which other answers matter, so repeat until none is left.
    while True:
        current = amounts()
        waiting = [
            place
            for place, item in found.items()
            if item.needs_a_look and amounts(place) != current
        ]
        if not waiting:
            return found
        for place in waiting:
            look(place)


def creative_answers(found: dict[Placement, Inspection]) -> dict[Placement, bool | None]:
    """Return the answers in the form that `allocate` uses."""
    return {place: item.result for place, item in found.items()}
