from __future__ import annotations

from datetime import date
from .models import EvidenceStatus


def parse_day(value: str | None) -> date | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(value[:10])
    except (TypeError, ValueError):
        return None


def classify_report(*, reported_on: str | None, settles_on: str | None,
                    as_of: str, settlement_required: bool = True) -> tuple[EvidenceStatus, str]:
    cutoff = parse_day(as_of)
    reported = parse_day(reported_on)
    settled = parse_day(settles_on)
    if cutoff is None:
        return EvidenceStatus.UNAVAILABLE, "Request cutoff is missing or malformed."
    if reported is None:
        return EvidenceStatus.UNAVAILABLE, "Report availability date is missing or malformed."
    if reported > cutoff:
        return EvidenceStatus.PENDING, "Report was reported after the request cutoff."
    if not settlement_required:
        return EvidenceStatus.CONFIRMED, "Report is available by cutoff; this record has no settlement requirement."
    if settled is None:
        return EvidenceStatus.SETTLEMENT_UNKNOWN, "Report is available, but settlement date is absent or malformed."
    if settled > cutoff:
        return EvidenceStatus.PARTIAL_WINDOW, "Report is available, but its settlement date is after the cutoff."
    return EvidenceStatus.CONFIRMED, "Report is available and settled by the cutoff."


def delivery_is_historical(delivery_date: str | None, as_of: str) -> tuple[bool, str]:
    event_day, cutoff = parse_day(delivery_date), parse_day(as_of)
    if event_day is None or cutoff is None:
        return False, "Delivery date or request cutoff is missing or malformed."
    return (event_day <= cutoff, "Delivery occurred on or before cutoff." if event_day <= cutoff else "Delivery occurred after cutoff.")
