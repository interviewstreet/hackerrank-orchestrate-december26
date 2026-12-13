"""Collects everything the agent found for one case, and turns it into a fact sheet.

Claude writes the explanation from this sheet alone. Every number in it was calculated
by code, and it names only records that were available at the cutoff.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from math import floor
from pathlib import Path
from typing import Any

from .allocation import Placement, Plan
from .benchmark import Benchmark
from .briefs import Conflict
from .comparison import FAIR, PENDING, Breakdown, Comparison, Fairness, combine, isolates_one_change, test_status
from .creative import served_facts
from .data import Case, Delivery, media_files
from .experiments import TestOption, best_option
from .inspection import Inspection
from .library import Library
from .media import Served, Window, is_video, served_window, video_length
from .performance import CONFIRMED, PARTIAL, Count, Rate, Result, meets
from .reader import Note, Reading
from .rules import KINDS, Rule, TestOnlyIfZero, WorstCase
from .speech import transcribe

VIDEO_TAGS = ("on_screen_text", "product_first_shown", "call_to_action")
IMAGE_TAGS = ("headline", "on_screen_text", "people", "objects", "setting", "offer", "call_to_action")


@dataclass(frozen=True)
class Findings:
    """The inputs for the explanation. `results` hold the totals of fair batches."""

    case: Case
    dataset: Path
    results: Sequence[Result]
    peers: Sequence[Result]
    reading: Reading
    notes: Sequence[Note]
    plan: Plan
    conflicts: Sequence[Conflict] = ()
    inspections: dict[Placement, Inspection] = field(default_factory=dict)
    test: Comparison | None = None
    fairness: Fairness | None = None
    breakdowns: Sequence[Breakdown] = ()
    benchmarks: Sequence[Benchmark] = ()
    options: Sequence[TestOption] = ()
    propose: bool = False
    propose_reason: str = ""

    @property
    def named_peers(self) -> list[Result]:
        """Peer reports that the request asks about, by ID or by brand."""
        ids = {item.reference.delivery_id for item in self.benchmarks if item.is_peer}
        if ids:
            return [row for row in self.peers if row.delivery_id in ids]
        brands = {
            item.ad["ad_id"] for item in self.case.peers if item.ad["brand"] in self.case.request["question"]
        }
        return [row for row in self.peers if row.ad_id in brands]

    @property
    def may_recommend(self) -> bool:
        """Creative ideas need a request for them, or a test that may be proposed."""
        blocked = not self.propose and any(isinstance(rule, TestOnlyIfZero) for rule in self.reading.rules)
        return not blocked and (self.propose or "creative_idea" in self.reading.asks)

    @property
    def keep_tested(self) -> bool:
        """True if the finished test proved that its new element should be kept."""
        if not self.test or not self.fairness or len(self.test.arms) != 2:
            return False
        if not isolates_one_change(self.test, self.fairness):
            return False
        before, after = (combine(arm.batches, self.case.request) for arm in self.test.arms)
        if before.primary_value is None or after.primary_value is None or not after.secondary.meets_limit:
            return False
        if after.primary_name == "cost_per_outcome":
            return after.primary_value < before.primary_value
        # Totals are only comparable per dollar.
        return after.primary_value / Fraction(str(after.spend_usd)) > (
            before.primary_value / Fraction(str(before.spend_usd))
        )


def usd(value: Any) -> str:
    amount = Fraction(str(value)) if isinstance(value, float) else Fraction(value)
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(int(amount)):,}" if amount.denominator == 1 else f"{sign}${abs(float(amount)):,.2f}"


def percent(value: Fraction) -> str:
    return f"{int(value)}%" if value.denominator == 1 else f"{float(value):.2f}%"


def words(name: str) -> str:
    return name.replace("_", " ")


def _safe(text: str | None) -> str:
    return (text or "").replace("</", "< /")


def _rate(rate: Rate, request: dict[str, Any], is_main: bool, what_if: bool = False) -> str:
    source = f" [{rate.source_id}]" if rate.source_id else ""
    if rate.status != CONFIRMED:
        due = f", expected {rate.settles_on}" if rate.settles_on else ""
        return f"{words(rate.metric)} {rate.status}{due}{source}"
    text = f"{words(rate.metric)} {rate.numerator} of {rate.denominator} = {percent(rate.percent)}"
    if rate.window_days:
        text += f" over {rate.window_days} days"
    if is_main:
        limit = Fraction(request["secondary_limit_pct"])
        verdict = "passes" if rate.meets_limit else "fails"
        text += f", {verdict} {request['secondary_operator']} {percent(limit)}"
        text += f", {float(abs(limit - rate.percent)):.2f} points from the limit"
        step = 1 if request["secondary_operator"] == "<=" else -1
        worse = rate.numerator + step
        if what_if and rate.meets_limit and 0 <= worse <= rate.denominator:
            next_rate = Fraction(100 * worse, rate.denominator)
            still = "still pass" if meets(next_rate, request["secondary_operator"], str(limit)) else "fail"
            change = "one more bad result" if step == 1 else "one good result fewer"
            text += f" ({change} among the same {rate.denominator}: {percent(next_rate)}, would {still})"
            if request["secondary_operator"] == "<=":
                most = floor(limit * rate.denominator / 100)
                text += f" (the group could have at most {most})"
    return text + source


def _count(count: Count) -> str:
    value = "pending" if count.value is None else f"{count.value:,}"
    partial = ", incomplete data" if count.status == PARTIAL else ""
    meaning = f", {count.definition}" if count.definition else ""
    return f"{words(count.event)} {value}{partial}{meaning}"


def _place(row: Result) -> str:
    names = ("region", "country", "audience", "channel", "device", "os", "language", "age_band")
    return ", ".join(str(row.scope[name]) for name in names if row.scope[name])


def result_line(found: Findings, row: Result, dates: dict[str, str]) -> str:
    """Describe one delivery, or the total of several fair batches."""
    request = found.case.request
    when = ", ".join(dict.fromkeys(dates[item] for item in row.delivery_id.split(" + ")))
    parts = [f"ran {when}", f"spent {usd(row.spend_usd)}", f"{row.impressions:,} impressions, {row.clicks:,} clicks"]
    parts += [_count(step) for step in row.steps]
    if row.outcome.status == CONFIRMED:
        # A peer reports its own outcome, which can differ from the client's.
        same = row.outcome.event == request["success_event"]
        name = "confirmed qualifying outcomes" if same else f"confirmed results of ANOTHER kind ({words(row.outcome.event)})"
        parts.append(f"{row.outcome.value:,} {name} [{row.outcome.source_id}]")
    else:
        due = f", expected {row.outcome.settles_on}" if row.outcome.settles_on else ""
        parts.append(f"qualifying outcomes {row.outcome.status}{due}")
    if row.primary_value is not None and row.outcome.event == request["success_event"]:
        is_count = row.primary_name == "max_confirmed_outcomes"
        if not is_count:
            parts.append(f"{words(row.primary_name)} {usd(round(row.primary_value, 2))}")
        if row.outcome.value:
            cost = Fraction(str(row.spend_usd)) / row.outcome.value
            if is_count or row.primary_name == "net_value":
                parts.append(f"cost per outcome {usd(round(cost, 2))}")
            if row.primary_name == "net_value":
                each = row.primary_value / Fraction(str(row.spend_usd))
                parts.append(f"net value per dollar spent {usd(round(each, 2))}")
    if not row.is_peer or row.secondary.source_id:
        parts.append(_rate(row.secondary, request, is_main=True, what_if=row.can_be_funded))
    parts += [_rate(rate, request, is_main=False) for rate in row.other_rates]
    for count in row.unsigned_counts:
        parts.append(f"UNSIGNED CLAIM, not evidence: {_count(count)}")
    if row.can_be_funded:
        cap = row.scope["max_spend_usd"]
        parts.append("no placement cap" if cap is None else f"placement cap {usd(cap)}")
        if row.limit and row.limit.max_spend_usd is not None:
            parts.append(f"cap for this ad {usd(row.limit.max_spend_usd)} [{row.limit.source_id}]")
    brands = {item.ad["ad_id"]: item.ad["brand"] for item in found.case.peers}
    status = f"peer ad of {brands[row.ad_id]}" if row.is_peer else "approved placement" if row.can_be_funded else "placement NOT approved"
    return f"[{row.delivery_id}] {row.ad_id} in {row.scope_id} ({_place(row)}), {status}: " + "; ".join(parts)


def _kind(rule: Rule) -> str:
    return next(kind for kind, form in KINDS.items() if type(rule) is form)


def _seconds(times: list[float]) -> str:
    return f"{times[0]:g} s" if times[0] == times[-1] else f"{times[0]:g}–{times[-1]:g} s"


def creative_lines(found: Findings, delivery: Delivery, library: Library) -> list[str]:
    """Describe what viewers saw and heard, limited to the part of a video that played."""
    ad, files = delivery.ad, media_files(delivery.ad)
    where = f"{ad['ad_id']} in {delivery.scope['scope_id']}"
    lines = [f"{where}: button “{ad['cta'] or 'none'}” <caption>{_safe(ad['ad_copy'])}</caption>"]
    if not files:
        return [*lines, "  text only, no image or video"]
    entry = library.get(files)
    tags = entry["tags"] if entry else {}
    if not is_video(files[0]):
        crop = found.reading.crops.get((ad["ad_id"], delivery.scope["scope_id"]))
        if crop:
            lines.append(f"  only the top {crop}% of the image is shown")
        for name in IMAGE_TAGS:
            lines += [f"  {words(name)}: {_safe(item['detail'])}" for item in tags.get(name, [])]
        return lines

    length = video_length(found.dataset / files[0])
    window: Window = served_window(delivery, length)
    lines += [f"  {fact}" for fact in served_facts(Served([], window, length, None))]
    for scene in tags.get("scenes", []):
        start, end = scene["from"]["timestamp_s"], scene["to"]["timestamp_s"]
        if start < window.end_s and end >= window.start_s:
            shown = _seconds([max(start, window.start_s), min(end, window.end_s)])
            lines.append(f"  scene at {shown}: {_safe(scene['detail'])}")
    for name in VIDEO_TAGS:
        for item in tags.get(name, []):
            times = [place["timestamp_s"] for place in item["seen_in"]]
            times = [time for time in times if window.start_s <= time <= window.end_s]
            if times:
                lines.append(f"  {words(name)} at {_seconds(times)}: {_safe(item['detail'])}")
    for line in transcribe(found.dataset, files[0]).between(window.start_s, window.end_s):
        lines.append(f"  spoken at {line.start_s:g}–{line.end_s:g} s: {_safe(line.text)}")
    for row in delivery.segments:
        start, end = row["segment_start_ms"] / 1000, row["segment_end_ms"] / 1000
        lines.append(
            f"  [{row['segment_report_id']}] {start:g}–{end:g} s: {row['playbacks_at_start']:,} playbacks at the start, "
            f"{row['playbacks_at_end']:,} at the end, {row['cta_clicks']:,} button clicks"
        )
    return lines


def _test_lines(found: Findings) -> list[str]:
    test, fairness = found.test, found.fairness
    status = test_status(test, fairness)
    lines = [f"[{test.comparison_id}] status: {status}"]
    for arm in test.arms:
        ids = ", ".join(row.delivery_id for row in arm.batches)
        line = f"- {arm.arm_id} is {arm.ad_id} ({ids})"
        if len(arm.batches) > 1 and status == "fair" and arm.in_one_placement:
            total = combine(arm.batches, found.case.request)
            line += f". Its batches may be added together: {usd(total.spend_usd)}, {total.outcome.value} outcomes"
            line += f", {_rate(total.secondary, found.case.request, is_main=True)}"
            if total.primary_value is not None:
                line += f", {words(total.primary_name)} {usd(round(total.primary_value, 2))}"
        elif len(arm.batches) > 1 and status == PENDING and fairness.result == FAIR:
            line += ". Its batches belong together, but their total is not final yet"
        elif len(arm.batches) > 1:
            line += ". Its batches must NOT be added together"
        lines.append(line)
    for change in test.changes:
        lines.append(f"- changed {change.element}: from “{_safe(change.before)}” to “{_safe(change.after)}”")
    lines += [f"- also changed, according to the notes: {_safe(item.quote)}" for item in fairness.other_changes]
    lines += [f"- problem: {_safe(item.quote)} ({item.why})" for item in fairness.problems]
    lines += [f"- held fixed, according to the notes: {_safe(text)}" for text in test.notes["held_fixed"]]
    credit = "no"
    whole = any(change.element in ("media", "playback window") for change in test.changes)
    if isolates_one_change(test, fairness):
        credit = "only the image or played part as a whole, not one detail in it" if whole else "yes"
    elif status == PENDING and fairness.result == FAIR and len(test.changes) == 1 and not fairness.other_changes:
        credit = "not yet. Only one element changed, so it can get the credit if the pending result confirms it"
    lines.append(f"- may a single changed element get the credit: {credit}")
    kept = "the image or played part as a whole" if whole else "it"
    better = f"yes, {kept} is proven better and may be kept" if found.keep_tested else "no"
    lines.append(f"- new element of {test.arms[-1].ad_id}: {better}")
    return lines


def fact_sheet(found: Findings, library: Library) -> str:
    """Write down everything the explanation may use."""
    request, plan = found.case.request, found.plan
    items = [*found.case.deliveries, *found.case.peers]
    dates = {item.id: item.row["delivery_date"] for item in items}
    by_id = {item.id: item for item in items}

    lines = [
        f"[{found.case.id}] Decision date: {request['as_of']}. Decision deadline: {request['decision_deadline']}.",
        f"Goal: {words(request['objective'])}. Qualifying outcome: {words(request['success_event'])}.",
        f"Limit: {words(request['secondary_metric'])} {request['secondary_operator']} {request['secondary_limit_pct']}%.",
        f"Budget: {usd(Fraction(request['budget_usd']))}.",
    ]
    if request["outcome_value_usd"]:
        lines.append(f"Value per outcome: {usd(Fraction(request['outcome_value_usd']))}.")
    if request["incentive_cost_usd"] and Fraction(request["incentive_cost_usd"]):
        lines.append(f"Incentive per outcome: {usd(Fraction(request['incentive_cost_usd']))}.")
    for item in found.conflicts:
        lines.append(f"The request and the brief differ on the {item.topic}; the request wins: {item.request_says}.")
    lines += ["", f"<request>{_safe(request['question'])}</request>"]
    lines += [f"The client also asks for: {words(topic)} (“{_safe(quote)}”)" for topic, quote in found.reading.asks.items()]

    lines += ["", "FINAL PLAN (decided, cannot be changed):"]
    for (ad_id, scope_id), amount in plan.amounts.items():
        lines.append(f"- {usd(amount)} to {ad_id} in {scope_id}")
    lines.append(f"- {usd(plan.unallocated_usd)} stays unallocated")
    if len(plan.ranked) > 1:
        lines.append("- order: " + ", then ".join(f"{ad_id} in {scope_id}" for ad_id, scope_id in plan.ranked))
    for item in plan.excluded:
        if item.reason not in ("placement is not eligible", "peer ad"):
            lines.append(f"- {item.ad_id} in {item.scope_id} gets nothing: {item.reason}")
    for name, values in plan.projections.items():
        shown = [f"{words(key)} {_projected(key, value)}" for key, value in values.items() if value is not None]
        lines.append(f"- forecast for {name}: {', '.join(shown)}")
    lines += [f"- note: {flag}" for flag in plan.flags]
    for rule in found.reading.rules:
        lines.append(f"- rule applied, {words(_kind(rule))}: “{_safe(rule.quote)}”")
        if isinstance(rule, WorstCase):
            lines.append(
                f"  worst case for {rule.ad_id}: {rule.counted} + {rule.unresolved} of {rule.total} = {percent(rule.percent)}; "
                f"best case: {rule.counted} of {rule.total} = {percent(Fraction(100 * rule.counted, rule.total))}"
            )

    lines += ["", "RESULTS:"]
    lines += [result_line(found, row, dates) for row in found.results]
    if found.named_peers:
        lines += ["", "PEER RESULTS (ideas and benchmarks only):"]
        lines += [result_line(found, row, dates) for row in found.named_peers]
    if found.notes:
        lines += ["", "SIGNED NOTES IN FORCE:"]
        for note in found.notes:
            places = "; ".join(f"{ad_id} in {scope_id}" for ad_id, scope_id in note.placements)
            lines.append(f"[{note.limit_ids[0]}] for {places}: <note>{_safe(note.text)}</note>")
    if found.inspections:
        lines += ["", "CREATIVE CHECKS AGAINST THE PLACEMENT RULES:"]
        for (ad_id, scope_id), item in found.inspections.items():
            for verdict in item.verdicts:
                seen = "; ".join(_safe(proof.detail) for proof in verdict.evidence)
                lines.append(f"- {ad_id} in {scope_id}, “{_safe(verdict.condition.quote)}”: {words(verdict.result)}. {seen}")
            if item.problem:
                lines.append(f"- {ad_id} in {scope_id}: could not be checked")
    if found.test and found.fairness:
        lines += ["", "FINISHED TEST:", *_test_lines(found)]
    else:
        lines += ["", "FINISHED TEST: none."]
    if found.breakdowns:
        lines += ["", "SAME AD IN SEVERAL PLACEMENTS:"]
        for item in found.breakdowns:
            places = ", ".join(row.scope_id for row in item.rows)
            lines.append(f"- {item.ad_id}, best first: {places}. They differ in: {', '.join(item.differs_in)}")
    if found.benchmarks:
        lines += ["", "BENCHMARK CHECK:"]
        for item in found.benchmarks:
            owner = "a peer report" if item.is_peer else "the client's own older report"
            lines.append(f"- {item.reference.delivery_id} is {owner}")
            lines.append(f"  usable for an engagement target: {'yes' if item.usable_for_engagement else 'no'}")
            lines.append(f"  usable for the client's goal: {'yes' if item.usable_for_goal else 'no'}")
            for check in item.checks:
                if not check.same:
                    lines.append(f"  {words(check.what)} differs: {check.reference}, client: {check.client}")
    lines += ["", f"NEW TEST: {'may be proposed' if found.propose else 'must not be proposed'}, because {found.propose_reason}."]
    for option in found.options:
        lines.append(f"- {option_line(option)}")
    if found.propose and (option := reported_option(found.options)):
        lines.append(f"- describe this offer if you propose a test: {option.name}")
    lines.append(f"CREATIVE RECOMMENDATIONS: {'allowed' if found.may_recommend else 'not allowed'}.")

    lines += ["", "CREATIVES AS VIEWERS SAW THEM:"]
    if not (found.may_recommend or found.test or found.inspections):
        # The question is not about images or videos, so captions and buttons are enough.
        for row in found.results:
            first = creative_lines(found, by_id[row.delivery_id.split(" + ")[0]], library)[0]
            if row.can_be_funded and first not in lines:
                lines.append(first)
    else:
        shown: dict[tuple[str, ...], str] = {}
        for row in [*(row for row in found.results if row.can_be_funded), *found.named_peers]:
            # The same image, or the same part of a video, is described once.
            first, *rest = creative_lines(found, by_id[row.delivery_id.split(" + ")[0]], library)
            if first in lines:
                continue
            lines.append(first)
            if rest and tuple(rest) in shown:
                lines.append(f"  the same image or video as {shown[tuple(rest)]}")
            else:
                shown[tuple(rest)] = f"{row.ad_id} in {row.scope_id}"
                lines += rest
    return "\n".join(lines)


def reported_option(options: Sequence[TestOption]) -> TestOption | None:
    """The offer to report: the best possible one, or else the one closest to possible.

    A late test still gives a useful result, but a test with too few people does not.
    """

    def distance(option: TestOption) -> tuple:
        failures = [option.enough_people, option.fits_budget, option.fits_deadline]
        return failures.count(False), [answer is False for answer in failures], option.cost_usd or 0

    return best_option(options) or min(options, key=distance, default=None)


def _projected(key: str, value: Any) -> str:
    return usd(value) if key.endswith("_usd") else str(value)


def option_line(option: TestOption) -> str:
    parts = [option.name]
    if option.cost_usd is not None:
        left = option.spare_usd
        gap = f"{usd(left)} to spare" if left >= 0 else f"{usd(-left)} short"
        fits = "fits" if option.fits_budget else "does not fit"
        parts.append(f"costs {usd(option.cost_usd)} in total, {usd(option.available_usd)} is left after the rollout, {fits}, {gap}")
    if option.people_per_arm is not None:
        enough = {True: ", enough people are available", False: ", too few people are available", None: ""}
        parts.append(f"needs {option.people_per_arm} people per arm{enough[option.enough_people]}")
    if option.results_ready:
        parts.append(f"results are ready on {option.results_ready}")
    if option.fits_deadline is not None:
        parts.append(f"due {option.results_due}, {'in time' if option.fits_deadline else 'too late'}")
    return "; ".join(parts)
