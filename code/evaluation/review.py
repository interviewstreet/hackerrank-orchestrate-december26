"""The second half of a verdict: Claude reviews what code cannot judge.

The reviewer sees the records, not the agent's reasoning. Every problem needs an exact
quote, and a serious one counts only if a second, separate look confirms it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agent import config
from agent.claude import BAD_ANSWER, Claude, ClaudeError, Image
from agent.media import Window, file_images, is_video, served_window, video_frames, video_length

from .checks import Plan
from .records import CaseRecords, Placement, Row

FRAME_STEP_S = 1.0
STEPS = (
    "read_request", "get_performance", "inspect_creative", "get_comparison", "allocate", "plan_test", "write_plan",
)  # fmt: skip
WRONG, WEAK = "wrong", "weak"

TEXT: dict[str, Any] = {"type": "string"}


def _object(**properties: Any) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _one_of(*values: str) -> dict[str, Any]:
    return {"type": "string", "enum": list(values)}


SCHEMA = _object(
    problems={
        "type": "array",
        "items": _object(
            step=_one_of(*STEPS), severity=_one_of(WRONG, WEAK), claim=TEXT, evidence=TEXT, explanation=TEXT
        ),
    },
    deviation=_one_of("none", "justified", "not_justified"),
    deviation_quote=TEXT,
    reason=TEXT,
)
CONFIRM_SCHEMA = _object(stands={"type": "boolean"}, why=TEXT)


@dataclass
class Review:
    """What the reviewer found. `confirmed` problems are the ones that fail a plan."""

    confirmed: list[Row] = field(default_factory=list)
    rejected: list[Row] = field(default_factory=list)  # reported once, but the second look disagreed
    weak: list[Row] = field(default_factory=list)
    reason: str = ""
    failure: str | None = None  # the review itself did not work


# --- What the reviewer reads ---


def _safe(text: str | None) -> str:
    """Keep dataset text from closing a tag early."""
    return (text or "").replace("<", "‹").replace(">", "›")


def _report(row: Row | None, what: str) -> str:
    if row is None:
        return f"{what}: no report"
    if "numerator" in row:
        value = None if row["numerator"] is None else f"{row['numerator']} of {row['denominator']}"
        if row["numerator"] is None and row["denominator"]:
            what += f" (cohort of {row['denominator']})"
    else:
        value = row["count"]
    if value is None:
        due = f", expected {row['settles_on']}" if row["settles_on"] else ""
        return f"{what}: pending{due} [{row['report_id']}]"
    return f"{what}: {value} [{row['report_id']}]"


def _other_reports(place: Placement, case: CaseRecords) -> list[str]:
    """Funnel steps, other metrics, and reports that are out of date or not signed."""
    used = {row["report_id"] for row in (*place.outcomes.values(), *place.secondary.values()) if row}
    names = {row["delivery_id"] for row in place.deliveries}
    lines = []
    for source_id, (table, row) in case.usable.items():
        if table not in ("outcome_reports", "secondary_reports") or source_id in used or row["delivery_id"] not in names:
            continue
        is_old = row.get("event") == case.request["success_event"] or row.get("metric") == case.request["secondary_metric"]
        label = "not in force: " if is_old else ""
        definition = f" ({_safe(row['measurement_definition'])})" if row.get("measurement_definition") else ""
        lines.append(f"    {label}{_report(row, row.get('event') or row['metric'])}, reported {row['reported_on']}{definition}")
    return lines


def record_lines(case: CaseRecords) -> list[str]:
    """All records of the case that existed at the cutoff."""
    request = case.request
    lines = []
    for place in sorted(case.placements.values(), key=lambda item: (-item.scope["eligible"], item.key[1], item.ad_id)):
        scope = place.scope
        where = ", ".join(
            str(scope[name])
            for name in ("region", "country", "audience", "channel", "device", "os", "language", "age_band")
            if scope[name]
        )
        state = "eligible" if scope["eligible"] else "NOT eligible, so it may not receive money"
        cap = "no cap" if scope["max_spend_usd"] is None else f"cap ${scope['max_spend_usd']:g}"
        lines.append(f"- {place.ad_id} in {scope['scope_id']} ({_safe(where)}; {state}; placement {cap})")
        for row in place.deliveries:
            name = row["delivery_id"]
            lines.append(
                f"    [{name}] {row['delivery_date']}: spent ${row['spend_usd']:g}, {row['impressions']} impressions, "
                f"{row['clicks']} clicks; {_report(place.outcomes[name], request['success_event'])}; "
                f"{_report(place.secondary[name], request['secondary_metric'])}"
            )
        lines += _other_reports(place, case)
        if place.limit:
            own = place.limit["max_spend_usd"]
            capacity = place.limit["remaining_capacity"]
            lines.append(
                f"    signed note [{place.limit['limit_id']}], ad cap {'none' if own is None else f'${own:g}'}"
                f"{'' if capacity is None else f', remaining capacity {capacity}'}: "
                f"<note>{_safe(place.limit['reason'])}</note>"
            )
    return lines


def case_text(case: CaseRecords, brief: tuple[str, str], plan: Plan, deviation: str | None) -> str:
    request = case.request
    facts = {name: value for name, value in request.items() if name != "question" and value}
    lines = [
        "REQUEST:",
        ", ".join(f"{name}: {value}" for name, value in facts.items()),
        f"<request>{_safe(request['question'])}</request>",
        "",
        f"BRIEF [{brief[0]}], background only, because the request wins if they differ:",
        f"<brief>{_safe(brief[1])}</brief>",
        "",
        f"RECORDS AVAILABLE ON {request['as_of']} (a report that is not listed did not exist yet):",
        *record_lines(case),
    ]
    peers = [
        row
        for table, row in case.usable.values()
        if table == "delivery_report" and (row["ad_id"], row["scope_id"]) not in case.placements
    ]
    if peers:
        lines += ["", "PEER ADS (other advertisers, for ideas and careful benchmarks):"]
    for row in peers:
        lines.append(
            f"- [{row['delivery_id']}] {row['ad_id']} ({_safe(case.ads[row['ad_id']]['brand'])}) in {row['scope_id']}, "
            f"{row['delivery_date']}: spent ${row['spend_usd']:g}, {row['impressions']} impressions, {row['clicks']} clicks"
        )
        for table, report in case.usable.values():
            if table in ("outcome_reports", "secondary_reports") and report["delivery_id"] == row["delivery_id"]:
                name = report.get("event") or report["metric"]
                window = f", {report['window_days']} days" if "window_days" in report else ""
                definition = report.get("measurement_definition")
                lines.append(f"    {_report(report, name)}{window}{f' ({_safe(definition)})' if definition else ''}")
    for test_id, rows in case.tests.items():
        lines += ["", f"FINISHED TEST [{test_id}]:"]
        for row in rows:
            lines.append(
                f"- {row['arm_id']}, {row['delivery_id']}: <design>{_safe(row['assignment_method'])} "
                f"{_safe(row['changed_element'])} {_safe(row['held_fixed'])}</design>"
            )
    segments = [row for table, row in case.usable.values() if table == "video_segment_metrics"]
    if segments:
        lines += ["", "VIDEO SEGMENTS (times in the original file):"]
    for row in segments:
        lines.append(
            f"- [{row['segment_report_id']}] {row['delivery_id']}, {row['segment_start_ms'] / 1000:g}–"
            f"{row['segment_end_ms'] / 1000:g} s: {row['playbacks_at_start']} playbacks at the start, "
            f"{row['playbacks_at_end']} at the end, {row['cta_clicks']} button clicks"
        )
    lines += ["", "ADS:"]
    shown = {source_id for source_id, (table, _) in case.usable.items() if table == "ads"}
    for ad_id in sorted(shown):
        ad = case.ads[ad_id]
        kind = "image or video attached" if ad["media_path"] else "text only"
        lines.append(f"- {ad_id} ({ad['ad_source']}, {kind}), button “{_safe(ad['cta'])}”: <caption>{_safe(ad['ad_copy'])}</caption>")

    amounts = [f"${float(amount):g} to {ad_id} in {scope_id}" for (ad_id, scope_id), amount in plan.amounts.items()]
    bounds = [
        {"ad": item["ad_variant_id"], "scope": item["scope"]["scope_id"], **extra}
        for item in plan.metrics
        if (
            extra := {name: item[name] for name in ("forecasts",) if name in item}
            | {name: value for name, value in item["secondary"].items() if "case" in name or "tolerated" in name}
        )
    ]
    metrics = [
        f"{item['ad_variant_id']} in {item['scope']['scope_id']}: {item['primary']['name']} {item['primary']['value']} "
        f"({item['primary']['status']}), {item['secondary']['name']} {item['secondary']['value']} "
        f"({item['secondary']['status']}, meets the limit: {item['secondary']['meets_limit']})"
        for item in plan.metrics
    ]
    lines += [
        "",
        "THE PLAN TO REVIEW:",
        "<plan>",
        f"Allocations: {', '.join(amounts) or 'none'}; ${float(plan.unallocated):g} stays unallocated",
        f"Metrics, already checked by code: {_safe('; '.join(metrics))}",
        f"Rationale: {_safe(plan.rationale)}",
        f"Comparisons and tests: {_safe(json.dumps(plan.comparisons, ensure_ascii=False))}",
        f"Creative recommendations: {_safe(json.dumps(plan.ideas, ensure_ascii=False))}",
        *([f"Forecasts and bounds: {json.dumps(bounds, ensure_ascii=False)}"] if bounds else []),
        "</plan>",
    ]
    if deviation:
        lines += ["", f"DEVIATION: {deviation}"]
    return "\n".join(lines)


# --- What the reviewer sees ---


@dataclass(frozen=True)
class _Served:
    """The fields that `served_window` needs."""

    id: str
    segments: list[Row]
    tests: list[Row]


def _images(case: CaseRecords, dataset: Path, ad_id: str) -> list[Image]:
    """Show what viewers saw of one ad: its images, or frames from the part of the video that played."""
    files = [line.strip() for line in case.ads[ad_id]["media_path"].splitlines() if line.strip()]
    if not files:
        return []
    if not is_video(files[0]):
        return [image for file in files for image in file_images(dataset, file)[0]]
    length = video_length(dataset / files[0])
    windows = []
    for place in case.placements.values():
        if place.ad_id == ad_id and place.scope["eligible"] == 1:
            for row in place.deliveries:
                name = row["delivery_id"]
                segments = [item for table, item in case.usable.values()
                            if table == "video_segment_metrics" and item["delivery_id"] == name]  # fmt: skip
                tests = [item for rows in case.tests.values() for item in rows if item["delivery_id"] == name]
                windows.append(served_window(_Served(name, segments, tests), length))
    window = Window(min(w.start_s for w in windows), max(w.end_s for w in windows)) if windows else Window(0, length)
    return video_frames(dataset / files[0], files[0], window, FRAME_STEP_S)


def ads_to_show(plan: Plan, case: CaseRecords, trace: Row | None) -> list[str]:
    """Choose the ads whose pictures matter: ideas, finished tests and checked conditions."""
    chosen = [item["ad_variant_id"] for item in plan.ideas if item["ad_variant_id"]]
    for item in plan.ideas:  # an idea can come from another ad
        chosen += re.findall(r"\bad_\d+\b", json.dumps(item))
    for rows in case.tests.values():
        chosen += [case.usable[row["delivery_id"]][1]["ad_id"] for row in rows if row["delivery_id"] in case.usable]
    for step in trace["steps"] if trace else ():
        if step["step"] == "inspect_creative":
            chosen += [item["ad_id"] for item in step["inspections"]]
    return [ad_id for ad_id in dict.fromkeys(chosen) if ad_id in case.ads]


def review_content(
    case: CaseRecords, dataset: Path, brief: tuple[str, str], plan: Plan, deviation: str | None, trace: Row | None
) -> list[str | Image]:
    content: list[str | Image] = [case_text(case, brief, plan, deviation)]
    number, shown = 0, {}
    for ad_id in ads_to_show(plan, case, trace):
        images = _images(case, dataset, ad_id)
        key = tuple((image.source, image.timestamp_s) for image in images)
        if not images:
            continue
        if key in shown:
            content.append(f"{ad_id} shows the same as {shown[key]}.")
            continue
        shown[key] = ad_id
        for image in images:
            number += 1
            at = "" if image.timestamp_s is None else f", {image.timestamp_s:g} s in the original video"
            content += [f"Image {number}: {ad_id}{at}", image]
    if number:
        content.append("If a signed note approves only a cropped image, viewers of the next booking will see only that part.")
    return content


# --- Reading the answer ---


def _plain(text: str) -> str:
    return re.sub(r"[\s\"“”'‘’\\‹›<>]+", " ", text).strip().lower()


def _check_quotes(answer: Row, content: list[str | Image], plan: Plan, deviation: str | None) -> None:
    """Refuse a problem or a justification that does not quote real text."""
    texts = [part for part in content if isinstance(part, str)]
    everything = _plain(" ".join(texts))
    written = _plain(" ".join([plan.rationale, json.dumps([plan.comparisons, plan.ideas], ensure_ascii=False)]))
    images = sum(isinstance(part, Image) for part in content)

    def bad(text: str) -> ClaudeError:
        return ClaudeError(BAD_ANSWER, text)

    for item in answer["problems"]:
        if not item["claim"].strip() and not item["evidence"].strip():
            raise bad("A problem needs a quote from the plan or from the sources")
        if _plain(item["claim"]) not in written and _plain(item["claim"]) not in everything:
            raise bad(f"This claim is not in the plan, word for word: {item['claim']!r}")
        if seen := re.match(r"Image (\d+):", item["evidence"]):
            if not 1 <= int(seen[1]) <= images:
                raise bad(f"Image {seen[1]} does not exist")
        elif _plain(item["evidence"]) not in everything:
            raise bad(f"This evidence is not in the sources, word for word: {item['evidence']!r}")
    if (answer["deviation"] == "none") == bool(deviation):
        raise bad("Judge the deviation if there is one, and only then")
    if answer["deviation"] == "justified":
        sources = _plain(texts[0].split("THE PLAN TO REVIEW:")[0])
        if not answer["deviation_quote"].strip() or _plain(answer["deviation_quote"]) not in sources:
            raise bad("The sentence that justifies the deviation is not in the request or a note, word for word")


def review(
    claude: Claude,
    case: CaseRecords,
    dataset: Path,
    brief: tuple[str, str],
    plan: Plan,
    deviation: str | None,
    trace: Row | None,
    record: Callable[[Row], None],
) -> Review:
    """Ask for a review, check its quotes, and confirm each serious problem in a second look."""
    content = review_content(case, dataset, brief, plan, deviation, trace)
    prompt = (config.PROMPTS_DIR / "review_plan.md").read_text(encoding="utf-8")
    answer, message = None, list(content)
    for attempt in (1, 2):
        try:
            answer = claude.ask(f"review {case.id}", prompt, message, SCHEMA, record, max_tokens=8_000)
            _check_quotes(answer, content, plan, deviation)
            break
        except ClaudeError as error:
            if error.is_temporary:
                raise
            if attempt == 2:
                return Review(failure=str(error))
            message = [*content, f"A check in code rejected an earlier answer: {error}\nGive a complete, corrected answer."]
    found = Review(reason=answer["reason"], weak=[item for item in answer["problems"] if item["severity"] == WEAK])
    serious = [item for item in answer["problems"] if item["severity"] == WRONG]
    if answer["deviation"] == "not_justified":
        serious.append(
            {"step": "allocate", "severity": WRONG, "claim": "", "evidence": deviation, "explanation": answer["reason"]}
        )
    confirm = (config.PROMPTS_DIR / "review_confirm.md").read_text(encoding="utf-8")
    for item in serious:
        problem = f"REPORTED PROBLEM:\nClaim: {item['claim'] or 'something is missing'}\nEvidence: {item['evidence']}\n{item['explanation']}"
        second = claude.ask(
            f"confirm {case.id}", confirm, [*content, problem], CONFIRM_SCHEMA, record, max_tokens=4_000
        )
        (found.confirmed if second["stands"] else found.rejected).append({**item, "second_look": second["why"]})
    return found
