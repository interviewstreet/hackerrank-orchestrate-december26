"""Runs one request from the records to the finished plan."""

from __future__ import annotations

from dataclasses import dataclass, replace

from . import rules as form
from .allocation import PlanError, allocate, hold
from .benchmark import check_benchmark
from .briefs import Briefs, find_conflicts
from .claude import Claude
from .comparison import combined_results, get_breakdowns, get_comparison, judge_fairness
from .data import Dataset
from .experiments import proposal_decision, test_options
from .findings import Findings
from .inspection import creative_answers, inspect_creatives
from .library import Library
from .performance import get_peer_performance, get_performance
from .reader import notes_in_force, read_request
from .trace import Trace
from .writer import Explanation, explain


@dataclass(frozen=True)
class Tools:
    """What every case shares."""

    dataset: Dataset
    briefs: Briefs
    library: Library
    claude: Claude


def run_case(case_id: str, tools: Tools, trace: Trace) -> tuple[Findings, Explanation]:
    """Answer one request. Each step is recorded before the next one starts."""
    folder = tools.dataset.folder
    case = tools.dataset.case(case_id)
    request = case.request
    brief = tools.briefs.get_brief(request["campaign_id"])
    conflicts = find_conflicts(request, brief)
    results = get_performance(case)
    trace.evidence(case, brief, conflicts, results)

    reading = read_request(tools.claude, case, results, trace.call)
    trace.step(
        "read_request",
        rules=reading.rules,
        conditions=[{"placement": place, "conditions": items} for place, items in reading.conditions.items()],
        crops=[{"placement": place, "top_percent": percent} for place, percent in reading.crops.items()],
        test_terms=reading.test_terms,
        asks=reading.asks,
        unhandled=reading.unhandled,
        problem=reading.problem,
    )
    values = form.signed_values(reading.rules)
    if values:
        results = get_performance(case, values)
    notes = notes_in_force(results)

    test, fairness = get_comparison(case, results, folder), None
    if test:
        fairness = judge_fairness(tools.claude, case, test, trace.call)
        results = combined_results(results, test, fairness, request, values)
        trace.step("get_comparison", comparison=test, fairness=fairness, results=results)

    # Without a reliable reading, some condition may be unknown. Then no money is spent.
    problem = reading.problem
    if not problem:
        try:
            allocate(request, results, reading.rules)
        except (PlanError, form.RuleError) as error:
            problem = f"The conditions do not fit the records: {error}"
    if problem:
        reading = replace(reading, rules=[], conditions={}, crops={}, problem=problem)
        inspections = {}
    else:
        inspections = inspect_creatives(tools.claude, case, folder, results, reading, trace.call)
    if inspections:
        trace.step("inspect_creative", inspections=list(inspections.values()))

    if problem:
        plan = hold(request, results, "its conditions could not be read reliably")
    else:
        plan = allocate(request, results, reading.rules, creative_answers(inspections))
    trace.step(
        "allocate",
        amounts=[{"placement": place, "usd": usd} for place, usd in plan.amounts.items()],
        unallocated_usd=plan.unallocated_usd,
        ranked=plan.ranked,
        excluded=plan.excluded,
        flags=plan.flags,
        projections=plan.projections,
        held=plan.held,
    )

    peers = get_peer_performance(case)
    propose, reason = proposal_decision(reading, results)
    found = Findings(
        case=case,
        dataset=folder,
        results=results,
        peers=peers,
        reading=reading,
        notes=notes,
        plan=plan,
        conflicts=conflicts,
        inspections=inspections,
        test=test,
        fairness=fairness,
        breakdowns=get_breakdowns(results),
        benchmarks=check_benchmark(case, results, peers),
        options=test_options(reading, plan.unallocated_usd),
        propose=propose,
        propose_reason=reason,
    )
    trace.step("plan_test", options=found.options, propose=propose, reason=reason, benchmarks=found.benchmarks)

    text = explain(tools.claude, found, tools.library, trace.call)
    trace.step("write_plan", explanation=text)
    return found, text
