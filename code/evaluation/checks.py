"""Checks that need no judgement: evidence, calculations and limits.

Each problem names the agent step that caused it, so a failed case shows where to look.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from math import floor
from typing import Any

from .records import CaseRecords, Placement, Row, passes

EVIDENCE, REASONING, DECISION = "evidence", "reasoning", "decision"
RECORD_ID = re.compile(r"\b(?:ad-limit|ad|scope|delivery|outcome-report|secondary-report|ab-test|video-segment|case)_\d+\b")


@dataclass(frozen=True)
class Problem:
    area: str
    step: str
    text: str


@dataclass(frozen=True)
class Plan:
    """One row of the CSV, with its JSON cells opened."""

    case_id: str
    amounts: dict[tuple[str, str], Fraction]
    unallocated: Fraction
    metrics: list[Row]
    ideas: list[Row]
    comparisons: list[Row]
    evidence: list[Row]
    rationale: str

    @classmethod
    def read(cls, row: dict[str, str]) -> Plan:
        allocations = json.loads(row["allocations_json"])
        return cls(
            row["case_id"],
            {
                (item["ad_variant_id"], item["scope"]["scope_id"]): Fraction(str(item["allocation_usd"]))
                for item in allocations
            },
            Fraction(row["unallocated_budget_usd"]),
            json.loads(row["decision_metrics_json"]),
            json.loads(row["creative_recommendations_json"]),
            json.loads(row["comparisons_json"]),
            json.loads(row["evidence_refs_json"]),
            row["rationale"],
        )

    @property
    def texts(self) -> str:
        return " ".join([self.rationale, json.dumps([self.ideas, self.comparisons], ensure_ascii=False)])


def _money(amount: Fraction) -> str:
    return f"${float(amount):,.2f}".removesuffix(".00")


def _name(key: tuple[str, str]) -> str:
    return f"{key[0]} in {key[1]}"


# --- Evidence ---


def check_evidence(plan: Plan, case: CaseRecords) -> list[Problem]:
    """Every cited record is real, belongs to the case and existed at the cutoff."""
    problems = []

    def add(step: str, text: str) -> None:
        problems.append(Problem(EVIDENCE, step, text))

    cited = {item["source_id"] for item in plan.evidence}
    used = cited | {item["source_id"] for item in plan.ideas if item.get("source_id")}
    used |= {item["comparison_id"] for item in plan.comparisons if item.get("comparison_id")}
    used |= set(RECORD_ID.findall(plan.texts))
    for source_id in sorted(used):
        if source_id in case.future:
            add("get_performance", f"{source_id} did not exist at the cutoff {case.request['as_of']}")
        elif source_id not in case.usable:
            add("get_performance", f"{source_id} is not a record of this case")

    if case.id not in cited:
        add("write_plan", "the request is not cited")
    for key in plan.amounts:
        if (place := case.placements.get(key)) is None:
            continue
        needed = {row["report_id"] for row in (*place.outcomes.values(), *place.secondary.values()) if row}
        if missing := sorted(needed - cited):
            add("write_plan", f"the money for {_name(key)} is not backed by {', '.join(missing)}")
    return problems


def check_trace(trace: Row, plan_row: dict[str, str], case: CaseRecords, brief: tuple[str, str]) -> list[Problem]:
    """The run used the right request and brief, never saw the future, and gave this plan."""
    problems = []
    steps = {step["step"]: step for step in trace["steps"]}

    def add(step: str, text: str) -> None:
        problems.append(Problem(EVIDENCE, step, text))

    if trace["status"] != "complete" or trace["final_row"] != plan_row:
        add("write_plan", "the plan in the trace is not the plan in the file")
    if steps.get("get_request", {}).get("request") != case.request:
        add("get_request", "the run used another request")
    if steps.get("get_brief", {}).get("file") != brief[0]:
        add("get_brief", f"the run did not use the brief {brief[0]}")
    for call in trace["model_calls"]:
        text = "\n".join(part for part in call["content"] if isinstance(part, str))
        if leaked := sorted(case.future & set(RECORD_ID.findall(text))):
            add("get_performance", f"Claude was shown future records: {', '.join(leaked)}")
    notes = " ".join([case.request["question"], *(p.limit["reason"] for p in case.placements.values() if p.limit)])
    for rule in steps.get("read_request", {}).get("rules", []):
        if _plain(rule["quote"]) not in _plain(notes):
            add("read_request", f"a rule quotes text that is in no source: {rule['quote']!r}")
    return problems


def _plain(text: str) -> str:
    return " ".join(text.split())


# --- Reasoning ---


def unit_values(case: CaseRecords, trace: Row | None) -> dict[str, Fraction]:
    """The value of one outcome per ad: from the request, or from a signed sentence."""
    if case.request["outcome_value_usd"]:
        return defaultdict(lambda: Fraction(case.request["outcome_value_usd"]))
    values = {}
    for step in trace["steps"] if trace else ():
        for rule in step.get("rules", []) if step["step"] == "read_request" else ():
            if "value_usd" in rule:
                amount = Fraction(str(rule["value_usd"]))
                # The number must really be in the quote. `check_trace` finds the quote in the sources.
                if any(Fraction(text) == amount for text in re.findall(r"\d+(?:\.\d+)?", rule["quote"])):
                    values[rule["ad_id"]] = amount
    return values


def main_metric(place: Placement, case: CaseRecords, values: dict[str, Fraction]) -> Fraction | None:
    """Recalculate the client's main metric from the raw counts."""
    goal, count = case.request["objective"], place.count
    if count is None:
        return None
    if goal == "cost_per_outcome":
        return place.spend / count if count else None
    if goal == "max_confirmed_outcomes":
        return Fraction(count)
    if case.request["outcome_value_usd"]:
        value = Fraction(case.request["outcome_value_usd"])
    elif place.ad_id in values:
        value = values[place.ad_id]
    else:
        return None
    return count * (value - Fraction(case.request["incentive_cost_usd"] or 0)) - place.spend


def _close(stated: Any, exact: Fraction) -> bool:
    return stated is not None and abs(Fraction(str(stated)) - exact) <= Fraction(51, 10_000)


def _part(place: Placement, delivery_id: str) -> Placement:
    """The same placement with only the named deliveries."""
    names = delivery_id.split(" + ")
    return Placement(
        place.ad_id,
        place.scope,
        [row for row in place.deliveries if row["delivery_id"] in names],
        {name: row for name, row in place.outcomes.items() if name in names},
        {name: row for name, row in place.secondary.items() if name in names},
        place.limit,
    )


def check_metrics(plan: Plan, case: CaseRecords, values: dict[str, Fraction]) -> list[Problem]:
    """Compare every reported metric with a new calculation from the raw records."""
    problems = []

    def add(text: str) -> None:
        problems.append(Problem(REASONING, "get_performance", text))

    reported = set()
    for entry in plan.metrics:
        key = entry["ad_variant_id"], entry["scope"]["scope_id"]
        reported.add(key)
        place = case.placements.get(key)
        if place is None:
            add(f"{_name(key)} has no delivery in this case")
            continue
        if "delivery_id" in entry:
            place = _part(place, entry["delivery_id"])
        primary, secondary = entry["primary"], entry["secondary"]
        if primary["name"] != case.request["objective"]:
            add(f"{_name(key)} reports {primary['name']}, but the goal is {case.request['objective']}")
        if "spend_usd" in entry and not _close(entry["spend_usd"], place.spend):
            add(f"{_name(key)} spent {_money(place.spend)}, not ${entry['spend_usd']}")
        if "qualifying_outcomes" in entry and entry["qualifying_outcomes"] != place.count:
            add(f"{_name(key)} has {place.count} qualifying outcomes, not {entry['qualifying_outcomes']}")
        exact = main_metric(place, case, values)
        if exact is not None and not _close(primary["value"], exact):
            add(f"{_name(key)}: the main metric is {float(exact):.2f}, not {primary['value']}")
        if place.count is None and primary["value"] is not None:
            add(f"{_name(key)}: the main result is not settled, but a value is reported")

        if secondary["name"] != case.request["secondary_metric"]:
            add(f"{_name(key)} reports {secondary['name']} instead of {case.request['secondary_metric']}")
        if secondary["operator"] != case.request["secondary_operator"] or Fraction(str(secondary["limit"])) != Fraction(
            case.request["secondary_limit_pct"]
        ):
            add(f"{_name(key)} reports another limit than the request")
        if place.rate is None:
            if secondary["value"] is not None or secondary["meets_limit"] is not None:
                add(f"{_name(key)}: {secondary['name']} is not settled, but a result is reported")
            continue
        bad, total = place.rate
        if not _close(secondary["value"], Fraction(100 * bad, total)):
            add(f"{_name(key)}: {secondary['name']} is {100 * bad / total:.2f}%, not {secondary['value']}%")
        if secondary["meets_limit"] is not passes(place.rate, case.request):
            add(f"{_name(key)}: meets_limit is wrong for {bad} of {total}")
        if "numerator" in secondary and (secondary["numerator"], secondary["denominator"]) != place.rate:
            add(f"{_name(key)}: the counts are {bad} of {total}")
    approved = {key for key, place in case.placements.items() if place.scope["eligible"] == 1}
    if missing := sorted(approved - reported):
        add(f"no metrics for {', '.join(map(_name, missing))}")
    return problems


def check_comparisons(plan: Plan, case: CaseRecords) -> list[Problem]:
    """Finished tests use the recorded arms, and proposals add up."""
    problems = []

    def add(step: str, text: str) -> None:
        problems.append(Problem(REASONING, step, text))

    analyzed = [item for item in plan.comparisons if item["status"] == "analyzed"]
    for item in analyzed:
        arms = {row["arm_id"] for row in case.tests.get(item["comparison_id"], [])}
        if arms != set(item["arms"]):
            add("get_comparison", f"{item['comparison_id']} has the arms {', '.join(sorted(arms)) or 'none'}")
    own = {key[0] for key in case.placements}
    for test_id, rows in case.tests.items():
        ads = {case.usable[row["delivery_id"]][1]["ad_id"] for row in rows if row["delivery_id"] in case.usable}
        if ads <= own and test_id not in {item["comparison_id"] for item in analyzed}:
            add("get_comparison", f"the finished test {test_id} is not explained")
    for item in plan.comparisons:
        if item["status"] != "proposed" or "estimated_cost_usd" not in item:
            continue
        cost, room = (Fraction(str(item[name])) for name in ("estimated_cost_usd", "available_for_test_usd"))
        if room != plan.unallocated:
            add("plan_test", f"{_money(room)} is given as free for the test, but {_money(plan.unallocated)} is left")
        if item["fits_budget"] is not (cost <= room):
            add("plan_test", f"fits_budget is wrong: the test costs {_money(cost)} and {_money(room)} is free")
    for item in plan.ideas:
        if item["ad_variant_id"] and item["ad_variant_id"] not in own:
            add("write_plan", f"the idea changes {item['ad_variant_id']}, which is not the client's ad")
    return problems


MONTHS = "January February March April May June July August September October November December".split()
SMALL = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}


def _days_in(text: str, year: int) -> list[date]:
    """All dates in a text: 2026-12-11 or December 11."""
    found = [date.fromisoformat(item) for item in re.findall(r"\b\d{4}-\d\d-\d\d\b", text)]
    for month, day in re.findall(rf"\b({'|'.join(MONTHS)}) (\d{{1,2}})\b", text):
        found.append(date(year, MONTHS.index(month) + 1, int(day)))
    return found


def check_texts(plan: Plan) -> list[Problem]:
    """Find empty or placeholder texts, such as a finding that only says "x"."""
    texts = [("rationale", plan.rationale)]
    for item in plan.comparisons:
        name = "finding" if item["status"] == "analyzed" else "decision_rule"
        texts.append((name, item.get(name) or ""))
    texts += [(name, item.get(name) or "") for item in plan.ideas for name in ("proposed_change", "reason") if name in item]
    return [
        Problem(REASONING, "write_plan", f"the {name} is not a complete text: {text!r}")
        for name, text in texts
        if len(text.split()) < 3
    ]


def check_test_dates(plan: Plan, case: CaseRecords) -> list[Problem]:
    """Calculate the result date again, straight from the sentences of the note or the request."""
    cutoff = date.fromisoformat(case.request["as_of"])
    question = case.request["question"]
    notes = {place.limit["reason"] for place in case.placements.values() if place.limit}
    problems = []
    for text in sorted(notes | {question}):
        begin = re.search(r"(?:begins|[Ss]tart(?:s|ing)?|slot is)(?: on)? ((?:[A-Z][a-z]+ \d{1,2})|(?:\d{4}-\d\d-\d\d))", text)
        review = re.search(r"(\w+)(?: more| full)? days? after (?:the )?delivery", text)
        rates = re.findall(r"(\d+) (?:assigned )?per arm (?:per|each) day", text)
        if not (begin and review and rates):
            continue
        start = _days_in(begin[1], cutoff.year)[0]
        wait = SMALL.get(review[1].lower()) or int(review[1])
        due = min((day for day in _days_in(question, cutoff.year) if day > cutoff), default=None)
        for item in plan.comparisons:
            if item["status"] != "proposed":
                continue
            if "results_ready_on" not in item:
                problems.append(Problem(REASONING, "plan_test", "the date of the test result is missing"))
                continue
            people = item["people_needed_per_arm"]
            right = {start + timedelta(days=-(-people // int(rate)) + wait) for rate in rates}
            ready = date.fromisoformat(item["results_ready_on"])
            if ready not in right:
                days = " or ".join(sorted(str(day) for day in right))
                problems.append(Problem(REASONING, "plan_test", f"the test result is ready on {days}, not on {ready}"))
            if due and item.get("fits_deadline") is not (ready <= due):
                problems.append(Problem(REASONING, "plan_test", f"fits_deadline is wrong: {ready} against {due}"))
    return problems


# --- Decision ---


def check_limits(plan: Plan, case: CaseRecords) -> list[Problem]:
    """Budget, eligibility, caps and the client's limit. No rule of a request can lift these."""
    problems = []

    def add(text: str) -> None:
        problems.append(Problem(DECISION, "allocate", text))

    budget = Fraction(case.request["budget_usd"])
    spent = sum(plan.amounts.values(), Fraction(0))
    if spent + plan.unallocated != budget or plan.unallocated < 0:
        add(f"{_money(spent)} spent and {_money(plan.unallocated)} left do not make {_money(budget)}")
    by_scope: dict[str, Fraction] = defaultdict(Fraction)
    metrics = {(item["ad_variant_id"], item["scope"]["scope_id"]): item for item in plan.metrics}
    for key, amount in plan.amounts.items():
        place = case.placements.get(key)
        if place is None or place.scope["eligible"] != 1:
            add(f"{_name(key)} may not receive money")
            continue
        by_scope[key[1]] += amount
        if place.limit and place.limit["max_spend_usd"] is not None:
            if amount > Fraction(str(place.limit["max_spend_usd"])):
                add(f"{_name(key)} gets {_money(amount)}, over its cap of ${place.limit['max_spend_usd']:g}")
        entry = metrics.get(key, {})
        is_package = any("option" in item for item in entry.get("forecasts", []))
        if not place.count:
            add(f"{_name(key)} has no confirmed qualifying outcome")
        if place.rate is None:
            if not entry.get("secondary", {}).get("worst_case_meets_limit"):
                add(f"{_name(key)} is funded, but {case.request['secondary_metric']} is not settled")
        elif not passes(place.rate, case.request) and not is_package:
            add(f"{_name(key)} is funded, but misses the limit on {case.request['secondary_metric']}")
    for scope_id, amount in by_scope.items():
        cap = case.scopes[scope_id]["max_spend_usd"]
        if cap is not None and amount > Fraction(str(cap)):
            add(f"{scope_id} gets {_money(amount)}, over its cap of ${cap:g}")
    return problems


def best_first(case: CaseRecords, values: dict[str, Fraction]) -> dict[tuple[str, str], Fraction] | None:
    """Split the budget by the plain method: best result per dollar first, up to each cap.

    Returns None if the main metric cannot be calculated. Requests can have rules of
    their own, so a difference from this split is a question and not yet an error.
    """
    ranked = []
    for place in case.placements.values():
        if place.scope["eligible"] != 1 or not place.count or place.rate is None or not passes(place.rate, case.request):
            continue
        if case.request["objective"] == "net_value":
            worth = main_metric(place, case, values)
            if worth is None:
                return None
            if worth <= 0:
                continue
        else:
            worth = Fraction(place.count)
        bad, total = place.rate
        gap = abs(Fraction(case.request["secondary_limit_pct"]) - Fraction(100 * bad, total))
        ranked.append((worth / place.spend, gap, place))
    left = Fraction(case.request["budget_usd"])
    used: dict[str, Fraction] = defaultdict(Fraction)
    amounts = {}
    for _, _, place in sorted(ranked, key=lambda item: (-item[0], -item[1], item[2].key)):
        room = [left]
        if (cap := place.scope["max_spend_usd"]) is not None:
            room.append(Fraction(str(cap)) - used[place.key[1]])
        if place.limit and place.limit["max_spend_usd"] is not None:
            room.append(Fraction(str(place.limit["max_spend_usd"])))
        amount = Fraction(floor(min(room) * 100), 100)
        if amount > 0:
            amounts[place.key] = amount
            used[place.key[1]] += amount
            left -= amount
    return amounts


def find_deviation(plan: Plan, case: CaseRecords, values: dict[str, Fraction]) -> str | None:
    """Describe how the plan differs from the plain method, for the reviewer to judge."""
    expected = best_first(case, values)
    if expected is None:
        return "The main metric needs values that are only in the text, so the order could not be checked in code."
    if expected == plan.amounts:
        return None

    def show(amounts: dict[tuple[str, str], Fraction]) -> str:
        return ", ".join(f"{_money(amount)} to {_name(key)}" for key, amount in sorted(amounts.items())) or "nothing"

    return f"Filling the best qualifying result first would fund {show(expected)}. The plan funds {show(plan.amounts)}."


def check_plan(
    row: dict[str, str], case: CaseRecords, brief: tuple[str, str], trace: Row | None = None
) -> tuple[list[Problem], str | None]:
    """Run every code check. Return the problems, and the deviation that needs a judgement."""
    plan = Plan.read(row)
    values = unit_values(case, trace)
    problems = check_evidence(plan, case)
    if trace:
        problems += check_trace(trace, row, case, brief)
    problems += check_metrics(plan, case, values) + check_comparisons(plan, case)
    problems += check_texts(plan) + check_test_dates(plan, case) + check_limits(plan, case)
    return problems, find_deviation(plan, case, values)
