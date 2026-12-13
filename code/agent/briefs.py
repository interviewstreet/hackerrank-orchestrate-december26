"""The `get_brief` tool: finds the campaign brief that belongs to a request."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .data import DatasetError, Row

# How a brief words its primary metric -> the matching `objective` in a request
GOAL_WORDING = {
    "Cost per ": "cost_per_outcome",
    "Net contribution ": "net_value",
    "Net fulfilled units ": "max_confirmed_outcomes",
}
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


class BriefNotFound(DatasetError):
    """No brief has this campaign ID."""


@dataclass(frozen=True)
class Brief:
    campaign_id: str
    file: str
    title: str
    about: str
    primary_metric: str
    qualifying_outcome: str
    total_budget_usd: float
    testing_allowance_usd: float
    decision_deadline: str
    text: str

    @property
    def objective(self) -> str:
        """The brief's goal, named the way requests name it."""
        for wording, objective in GOAL_WORDING.items():
            if self.primary_metric.startswith(wording):
                return objective
        raise DatasetError(f"{self.file}: unknown primary metric wording: {self.primary_metric}")

    @property
    def deadline_days(self) -> int:
        """Days allowed between the reporting cutoff and the decision."""
        match = re.match(r"Within (\w+) (days|hours) of the reporting cutoff", self.decision_deadline)
        if match is None:
            raise DatasetError(f"{self.file}: unknown deadline wording: {self.decision_deadline}")
        amount, unit = match.groups()
        number = int(amount) if amount.isdigit() else NUMBER_WORDS[amount]
        return number // 24 if unit == "hours" else number


@dataclass(frozen=True)
class Conflict:
    """A point where the request and the brief disagree. The request always wins."""

    topic: str
    request_says: str
    brief_says: str


def parse_brief(path: Path) -> Brief:
    text = path.read_text(encoding="utf-8")

    def find(pattern: str, what: str) -> str:
        match = re.search(pattern, text, re.MULTILINE | re.DOTALL)
        if match is None:
            raise DatasetError(f"{path.name}: missing {what}")
        return match[1].strip()

    def item(label: str) -> str:
        return find(rf"^- \*\*{label}\*\* ([^\n]+)", label)

    def dollars(label: str) -> float:
        amount = re.search(r"USD ([\d,]+(?:\.\d+)?)", item(label))
        if amount is None:
            raise DatasetError(f"{path.name}: no amount in {label}")
        return float(amount[1].replace(",", ""))

    return Brief(
        campaign_id=item("Campaign ID").strip("`"),
        file=path.name,
        title=find(r"^# ([^\n]+)", "title"),
        about=find(r"^## What the campaign is about\s+(.+?)(?=^## )", "description"),
        primary_metric=item("Primary metric"),
        qualifying_outcome=item("Qualifying outcome"),
        total_budget_usd=dollars("Total budget"),
        testing_allowance_usd=dollars("Testing allowance"),
        decision_deadline=item("Decision deadline"),
        text=text,
    )


class Briefs:
    """All campaign briefs, found by campaign ID."""

    def __init__(self, dataset: Path) -> None:
        self._by_campaign: dict[str, Brief] = {}
        for path in sorted((dataset / "campaign_briefs").glob("*.md")):
            brief = parse_brief(path)
            if other := self._by_campaign.get(brief.campaign_id):
                raise DatasetError(f"{brief.campaign_id} is in both {other.file} and {brief.file}")
            self._by_campaign[brief.campaign_id] = brief

    def __len__(self) -> int:
        return len(self._by_campaign)

    def get_brief(self, campaign_id: str) -> Brief:
        """Agent tool: return the brief for a campaign."""
        try:
            return self._by_campaign[campaign_id]
        except KeyError:
            raise BriefNotFound(f"No campaign brief has the ID {campaign_id!r}") from None


def find_conflicts(request: Row, brief: Brief) -> list[Conflict]:
    """Compare a request with its brief.

    A smaller request budget is normal, because a request spends part of the total.
    """
    conflicts = []
    if request["objective"] != brief.objective:
        conflicts.append(Conflict("goal", request["objective"], brief.objective))

    if float(request["budget_usd"]) > brief.total_budget_usd:
        conflicts.append(
            Conflict("budget", f"${request['budget_usd']}", f"${brief.total_budget_usd:g} in total")
        )

    days = (date.fromisoformat(request["decision_deadline"]) - date.fromisoformat(request["as_of"])).days
    if days > brief.deadline_days:
        conflicts.append(
            Conflict("deadline", f"{days} days after the cutoff", f"{brief.deadline_days} days")
        )
    return conflicts
