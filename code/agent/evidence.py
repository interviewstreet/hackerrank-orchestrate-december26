"""Builds `evidence_refs_json`. Code picks the records and describes them, so each ID is real."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from fractions import Fraction

from .data import Case, Delivery, Row
from .findings import Findings, usd, words
from .performance import PARTIAL


class EvidenceError(ValueError):
    """A record cannot be cited."""


def known_records(case: Case) -> set[str]:
    """Every record that belongs to the case and was available at the cutoff."""
    ids = {case.id, *(scope["scope_id"] for scope in case.scopes)}
    for item in (*case.deliveries, *case.peers):
        ids |= {item.id, item.ad["ad_id"]}
        ids |= {row["report_id"] for row in (*item.outcomes, *item.secondary)}
        ids |= {row["limit_id"] for row in item.limits}
        ids |= {row["comparison_id"] for row in item.tests}
        ids |= {row["segment_report_id"] for row in item.segments}
    return ids


def _day(value: str) -> str:
    found = date.fromisoformat(value)
    return f"{found:%b} {found.day}"


def _first_upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def evidence_refs(found: Findings, also_used: Iterable[str] = ()) -> list[Row]:
    """Cite the request, every approved result, the limits in force and whatever else was used."""
    case, request = found.case, found.case.request
    items: dict[str, Delivery] = {item.id: item for item in (*case.deliveries, *case.peers)}
    wanted = set(also_used)
    if unknown := wanted - known_records(case):
        raise EvidenceError(f"These records are not part of {case.id}: {sorted(unknown)}")
    if found.test:
        wanted |= {found.test.comparison_id}
        wanted |= {row.delivery_id for arm in found.test.arms for row in arm.batches}
    wanted |= {item.reference.delivery_id for item in found.benchmarks}

    refs: dict[str, str] = {}

    def cite(source_id: str | None, detail: str) -> None:
        if source_id:
            refs.setdefault(source_id, detail)

    cite(
        case.id,
        f"{_first_upper(words(request['objective']))} for {words(request['success_event'])}. "
        f"The budget is {usd(Fraction(request['budget_usd']))} and the evidence cutoff is {_day(request['as_of'])}.",
    )

    funded = set(found.plan.amounts)
    for row in (*found.results, *found.peers):
        ids = row.delivery_id.split(" + ")
        if not row.can_be_funded and not wanted & {*ids, row.ad_id}:
            continue
        place = row.scope["region"] or row.scope["country"]
        if row.can_be_funded:
            cap = row.scope["max_spend_usd"]
            limit = "No spend cap" if cap is None else f"Spend cap {usd(cap)}"
            cite(row.scope_id, f"Approved placement in {place}. {limit}.")
        elif row.scope["case_id"] == case.id:
            cite(row.scope_id, f"Placement in {place} that is not approved for this budget.")

        # A combined result names one report per batch, so each batch keeps its own count.
        for item in (items[name] for name in ids):
            outcomes = {report["report_id"]: report for report in item.outcomes}
            for source_id in (row.outcome.source_id or "").split(" + "):
                if report := outcomes.get(source_id):
                    count = "pending" if report["count"] is None else f"{report['count']:,}"
                    cite(source_id, f"{item.ad['ad_id']} in {place}: {count} qualifying outcomes.")
            rates = {report["report_id"]: report for report in item.secondary}
            for rate in (row.secondary, *row.other_rates):
                for source_id in (rate.source_id or "").split(" + "):
                    if report := rates.get(source_id):
                        name = _first_upper(words(report["metric"]))
                        if report["numerator"] is None:
                            due = f" Expected {_day(report['settles_on'])}." if report["settles_on"] else ""
                            cite(source_id, f"{name} for {item.ad['ad_id']} in {place} is pending.{due}")
                        else:
                            cite(
                                source_id,
                                f"{name} for {item.ad['ad_id']} in {place} was "
                                f"{report['numerator']} of {report['denominator']}.",
                            )
            if (row.ad_id, row.scope_id) in funded or wanted & {item.id, item.ad["ad_id"]}:
                cite(
                    item.id,
                    f"{item.ad['ad_id']} ran in {place} on {_day(item.row['delivery_date'])} "
                    f"and spent {usd(item.row['spend_usd'])}.",
                )
            for step in row.steps:
                if step.source_id in wanted:
                    note = " The data is incomplete." if step.status == PARTIAL else ""
                    cite(step.source_id, f"{_first_upper(words(step.event))} count for {item.ad['ad_id']}.{note}")
        if row.can_be_funded and row.limit:
            cap = row.limit.max_spend_usd
            text = "Signed note without a spend cap" if cap is None else f"Signed cap of {usd(cap)}"
            cite(row.limit.source_id, f"{text} for {row.ad_id} in {place}.")

    if found.test:
        ads = " and ".join(arm.ad_id for arm in found.test.arms)
        changed = ", ".join(change.element for change in found.test.changes)
        cite(found.test.comparison_id, f"Finished test of {ads}. Changed: {changed}.")
    checked = {ad_id for ad_id, _ in found.inspections}
    for item in items.values():
        ad = item.ad
        if ad["ad_id"] in wanted | checked:
            cite(ad["ad_id"], f"{ad['brand']} caption, button and creative.")
        for part in item.segments:
            if part["segment_report_id"] in wanted:
                start, end = part["segment_start_ms"] / 1000, part["segment_end_ms"] / 1000
                cite(
                    part["segment_report_id"],
                    f"{ad['ad_id']} from {start:g} to {end:g} s: {part['playbacks_at_start']:,} playbacks at the "
                    f"start and {part['cta_clicks']:,} button clicks.",
                )
    for source_id in sorted(wanted - refs.keys()):
        cite(source_id, "Used in the explanation.")
    return [{"source_id": source_id, "detail": detail} for source_id, detail in refs.items()]
