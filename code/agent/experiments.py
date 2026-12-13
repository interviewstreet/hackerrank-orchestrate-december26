"""Plans a new test: whether to propose one, what it costs and when its results are ready."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from math import ceil

from . import rules as form
from .performance import CONFIRMED, Result
from .reader import Reading, TestTerms


@dataclass(frozen=True)
class TestOption:
    """One offered slot or price. None means that the request does not say."""

    name: str
    source_id: str
    cost_usd: Fraction | None
    available_usd: Fraction
    fits_budget: bool | None
    people_per_arm: int | None
    enough_people: bool | None
    results_ready: str | None
    results_due: str | None
    fits_deadline: bool | None

    @property
    def spare_usd(self) -> Fraction | None:
        """Money left after the test. Negative means a shortfall."""
        return None if self.cost_usd is None else self.available_usd - self.cost_usd

    @property
    def is_possible(self) -> bool:
        return False not in (self.fits_budget, self.enough_people, self.fits_deadline)


def test_cost(terms: TestTerms) -> Fraction | None:
    """Both arms plus one-time fees. A stated total already includes everything."""
    if terms.total_cost_usd is not None:
        return terms.total_cost_usd
    if terms.media_per_arm_usd is None:
        return None
    return 2 * terms.media_per_arm_usd + (terms.setup_fee_usd or 0)


def results_ready(terms: TestTerms) -> str | None:
    """Add full delivery days, then review days. The start date is day zero."""
    if None in (terms.start_date, terms.people_needed_per_arm, terms.people_per_arm_per_day):
        return None
    if terms.people_per_arm_per_day <= 0:
        return None
    days = ceil(Fraction(terms.people_needed_per_arm, terms.people_per_arm_per_day)) + (terms.review_days or 0)
    return (date.fromisoformat(terms.start_date) + timedelta(days=days)).isoformat()


def test_options(reading: Reading, unallocated_usd: Fraction) -> list[TestOption]:
    """Agent tool: check each offered test against the money left after the rollout."""
    deadlines = {terms.results_due for terms in reading.test_terms if terms.results_due}
    due = min(deadlines) if deadlines else None  # the earliest one, if several are stated
    found = []
    for terms in reading.test_terms:
        cost, ready = test_cost(terms), results_ready(terms)
        if cost is None and ready is None:
            continue  # only a deadline
        needed, available = terms.people_needed_per_arm, terms.people_available_per_arm
        found.append(
            TestOption(
                name=terms.name,
                source_id=terms.source_id,
                cost_usd=cost,
                available_usd=unallocated_usd,
                fits_budget=None if cost is None else cost <= unallocated_usd,
                people_per_arm=needed,
                enough_people=None if None in (needed, available) else available >= needed,
                results_ready=ready,
                results_due=due,
                fits_deadline=None if None in (ready, due) else ready <= due,
            )
        )
    return found


def best_option(options: Sequence[TestOption]) -> TestOption | None:
    """The largest test that is possible. With equal sizes, the cheapest."""
    possible = [option for option in options if option.is_possible]
    return min(
        possible,
        key=lambda option: (-(option.people_per_arm or 0), option.cost_usd or 0, option.name),
        default=None,
    )


def proposal_decision(reading: Reading, results: Sequence[Result]) -> tuple[bool, str]:
    """Say whether a new test should be proposed, and why."""
    for rule in form.of_kind(reading.rules, form.TestOnlyIfZero):
        rows = [row for row in results if row.ad_id == rule.ad_id and row.can_be_funded]
        if not rows or any(row.outcome.status != CONFIRMED for row in rows):
            return False, f"{rule.ad_id} has no settled count yet"
        count = sum(row.outcome.value for row in rows)
        if count:
            return False, f"{rule.ad_id} has {count} settled outcomes, not zero"
        return True, f"{rule.ad_id} has a settled count of zero"
    if "new_test" in reading.asks or reading.test_terms:
        return True, "the request asks for a test"
    return False, "the request does not ask for a test"
