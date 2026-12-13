"""Writes the text of a plan. The numbers and the money are already fixed at this point.

Claude writes the rationale, the test finding, the proposal and the creative ideas from
the fact sheet. Code checks every number, quote, record and rule before accepting them.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from . import config, numbers
from .claude import BAD_ANSWER, Claude, ClaudeError, Content, Recorder
from .data import Row
from .evidence import EvidenceError, evidence_refs, known_records
from .experiments import TestOption
from .findings import Findings, fact_sheet, reported_option
from .library import Library
from .media import served_media

MAX_RATIONALE_WORDS = 80  # the prompt asks for 60, because Claude cannot count exactly
BASES = ("tested_result", "placement_rule", "creative_detail", "request")
# Claude once returned "x" as a test finding. A real sentence is never this short.
FEWEST_WORDS = {"rationale": 8, "finding": 8, "decision_rule": 8, "proposed_change": 3, "reason": 4}
ARM_FRAME_STEP_S = 1.0  # enough to see what differs between two videos
QUOTED = re.compile(r"[“\"]([^”\"]+)[”\"]")

TEXT: dict[str, Any] = {"type": "string"}


def _object(**properties: Any) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _list(items: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": items}


SCHEMA = _object(
    calculations=_list(_object(what=TEXT, formula=TEXT, result=TEXT)),
    rationale=TEXT,
    finished_test=_list(_object(varied=_list(TEXT), held_fixed=_list(TEXT), finding=TEXT)),
    new_test=_list(_object(arms=_list(TEXT), varied=_list(TEXT), held_fixed=_list(TEXT), decision_rule=TEXT)),
    creative_recommendations=_list(
        _object(
            action={"type": "string", "enum": ["keep", "edit", "make"]},
            basis={"type": "string", "enum": list(BASES)},
            ad_id=TEXT,
            element=TEXT,
            proposed_change=TEXT,
            reference=TEXT,
            reason=TEXT,
            source_id=TEXT,
        )
    ),
    also_used=_list(TEXT),
)


@dataclass(frozen=True)
class Explanation:
    """The checked text columns of one plan."""

    rationale: str
    comparisons: list[Row] = field(default_factory=list)
    creative_recommendations: list[Row] = field(default_factory=list)
    evidence: list[Row] = field(default_factory=list)
    calculations: list[Row] = field(default_factory=list)  # for the trace
    rejected: list[str] = field(default_factory=list)  # why earlier answers were refused
    problem: str | None = None


def _bad(message: str) -> ClaudeError:
    return ClaudeError(BAD_ANSWER, message)


def _squash(text: str) -> str:
    return " ".join(text.split())


def feasibility(option: TestOption) -> Row:
    """The cost and timing fields for a proposed test. Only stated details are included."""
    fields: Row = {}

    def number(value: Any) -> int | float:
        return int(value) if value == int(value) else round(float(value), 2)

    if option.cost_usd is not None:
        fields["estimated_cost_usd"] = number(option.cost_usd)
        fields["available_for_test_usd"] = number(option.available_usd)
        fields["fits_budget"] = option.fits_budget
    if option.people_per_arm is not None:
        fields["people_needed_per_arm"] = option.people_per_arm
        if option.enough_people is not None:
            fields["enough_people"] = option.enough_people
    if option.results_ready:
        fields["results_ready_on"] = option.results_ready
    if option.fits_deadline is not None:
        fields["fits_deadline"] = option.fits_deadline
    return fields


def _require_sentence(name: str, text: str) -> None:
    if len(text.split()) < FEWEST_WORDS[name]:
        raise _bad(f"{name!r} is not a complete text: {text!r}")


def read_answer(answer: Mapping[str, Any], found: Findings, sheet: str) -> Explanation:
    """Check Claude's text against the fact sheet, and build the output columns."""
    facts = numbers.read(sheet)
    plain_sheet = _squash(sheet)
    try:
        extra = [numbers.check_calculation(item["formula"], item["result"], facts) for item in answer["calculations"]]

        def check(*texts: str) -> None:
            for text in texts:
                if "fact sheet" in text.lower():
                    raise _bad("Do not mention the fact sheet. The client does not know it")
                numbers.check(text, facts, extra)

        rationale = _squash(answer["rationale"])
        if len(rationale.split()) > MAX_RATIONALE_WORDS:
            raise _bad(f"The rationale has {len(rationale.split())} words. The maximum is {MAX_RATIONALE_WORDS}")
        check(rationale)
        _require_sentence("rationale", rationale)

        comparisons = []
        if found.test is None and answer["finished_test"]:
            raise _bad('This case has no finished test, so "finished_test" must be an empty list')
        if found.test is not None and len(answer["finished_test"]) != 1:
            raise _bad('"finished_test" needs exactly one entry for the finished test')
        for item in answer["finished_test"]:
            if not item["varied"] or not item["held_fixed"]:
                raise _bad("The finished test needs what varied and what stayed fixed")
            _require_sentence("finding", item["finding"])
            check(item["finding"], *item["varied"], *item["held_fixed"])
            comparisons.append(
                {
                    "status": "analyzed",
                    "comparison_id": found.test.comparison_id,
                    "arms": [arm.arm_id for arm in found.test.arms],
                    "varied": item["varied"],
                    "held_fixed": item["held_fixed"],
                    "finding": _squash(item["finding"]),
                }
            )

        if answer["new_test"] and not found.propose:
            raise _bad(f"A new test must not be proposed, because {found.propose_reason}")
        if found.propose and found.options and "new_test" in found.reading.asks and not answer["new_test"]:
            raise _bad(
                'The client asks about a test with a stated price or date. Describe it in "new_test", '
                "also if it is too expensive or too late"
            )
        if len(answer["new_test"]) > 1:
            raise _bad("Propose one test at most")
        for item in answer["new_test"]:
            if len(item["arms"]) < 2 or not item["varied"] or not item["held_fixed"]:
                raise _bad("A proposed test needs two arms, what varies and what stays fixed")
            _require_sentence("decision_rule", item["decision_rule"])
            check(item["decision_rule"], *item["arms"], *item["varied"], *item["held_fixed"])
            option = reported_option(found.options)
            comparisons.append(
                {
                    "status": "proposed",
                    "comparison_id": None,
                    "arms": item["arms"],
                    "varied": item["varied"],
                    "held_fixed": item["held_fixed"],
                    **(feasibility(option) if option else {}),
                    "decision_rule": _squash(item["decision_rule"]),
                }
            )

        known = known_records(found.case)
        own_ads = {row.ad_id for row in found.results}
        used = set(answer["also_used"])
        ideas = []
        if answer["creative_recommendations"] and not found.may_recommend:
            raise _bad("Creative recommendations are not allowed for this request")
        for item in answer["creative_recommendations"]:
            if item["ad_id"] and item["ad_id"] not in own_ads:
                raise _bad(f"{item['ad_id']!r} is not one of the client's ads. Use an empty text for a new idea")
            if not item["element"].strip():
                raise _bad("A creative recommendation needs an element")
            _require_sentence("proposed_change", item["proposed_change"])
            _require_sentence("reason", item["reason"])
            if item["source_id"] not in known:
                raise _bad(f"{item['source_id']!r} is not a record of this case")
            if item["action"] == "keep" and item["basis"] == "tested_result" and not found.keep_tested:
                raise _bad("No finished test proves that this element should be kept")
            for quote in QUOTED.findall(item["reference"]):
                if _squash(quote).rstrip(".,…") not in plain_sheet:
                    raise _bad(f"This reference does not exist word for word: {quote!r}")
            check(item["reference"], item["proposed_change"], item["reason"], item["element"])
            used |= {item["source_id"], *([item["ad_id"]] if item["ad_id"] else [])}
            idea = {"ad_variant_id": item["ad_id"] or None, "element": item["element"]}
            if item["reference"].strip():
                idea["reference"] = item["reference"]
            idea |= {name: item[name] for name in ("proposed_change", "reason", "source_id")}
            ideas.append(idea)

        mentioned = numbers.read(" ".join([rationale, *(str(item) for item in comparisons), *(str(i) for i in ideas)]))
        evidence = evidence_refs(found, used | (mentioned.records & known))
    except (numbers.NumberError, EvidenceError) as error:
        raise _bad(str(error)) from error
    return Explanation(rationale, comparisons, ideas, evidence, list(answer["calculations"]))


def arm_images(found: Findings) -> Content:
    """Show what viewers of each arm saw, if a finished test changed the image or the video."""
    if not found.test or not {change.element for change in found.test.changes} & {"media", "playback window"}:
        return []
    deliveries = {item.id: item for item in found.case.deliveries}
    content: Content = []
    for arm in found.test.arms:
        content.append(f"What viewers of {arm.arm_id} ({arm.ad_id}) saw:")
        served = served_media(found.dataset, deliveries[arm.batches[0].delivery_id], step_s=ARM_FRAME_STEP_S)
        for image in served.images:
            if image.timestamp_s is not None:
                content.append(f"{image.timestamp_s:g} s in the original file:")
            content.append(image)
        if not served.images:
            content.append("no image or video")
    return content


def explain(claude: Claude, found: Findings, library: Library, record: Recorder) -> Explanation:
    """Ask Claude for the text. It gets two corrections, then the case is flagged."""
    system = (config.PROMPTS_DIR / "write_plan.md").read_text(encoding="utf-8")
    sheet = fact_sheet(found, library)
    images = arm_images(found)
    content: Content = [sheet, *images]
    rejected: list[str] = []
    for _ in range(3):
        try:
            answer = claude.ask(f"write plan {found.case.id}", system, content, SCHEMA, record, max_tokens=8_000)
            return replace(read_answer(answer, found, sheet), rejected=rejected)
        except ClaudeError as error:
            if error.is_temporary:
                raise
            rejected.append(str(error))
            reasons = "\n".join(f"- {reason}" for reason in rejected)
            content = [sheet, *images, f"A check in code rejected earlier answers:\n{reasons}\nGive a complete, corrected answer."]
    # The plan itself is still valid, so it gets a plain text made by code.
    return Explanation(
        plain_rationale(found), evidence=evidence_refs(found), rejected=rejected, problem=rejected[-1]
    )


def plain_rationale(found: Findings) -> str:
    """A simple text for the rare case that no written text passes the checks."""
    request, plan = found.case.request, found.plan
    places = {row.scope_id: row.scope["region"] or row.scope["country"] for row in found.results}
    funded = " and ".join(f"{ad_id} in {places[scope_id]}" for ad_id, scope_id in plan.amounts)
    goal = request["objective"].replace("_", " ")
    metric = request["secondary_metric"].replace("_", " ")
    if plan.held:
        return f"Hold the spend, because {plan.held}. A person should read this request before any money is spent."
    if not funded:
        return f"Hold the spend. No approved ad has settled results that meet the {metric} limit."
    return f"Fund {funded}. This is the best supported choice for {goal} within the {metric} limit and the caps."
