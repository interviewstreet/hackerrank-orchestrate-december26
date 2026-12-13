from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import sqlite3
from typing import Iterable


def _timestamp(value: str, *, date_is_end: bool = False) -> datetime:
    parsed = datetime.fromisoformat(value)
    if len(value) <= 10 and date_is_end:
        parsed += timedelta(days=1)
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def qualifying_unique_people(events: Iterable[dict], *, as_of: str, cohort_id: str) -> set[str]:
    """Count first intended-guide delivery per person within 48h of an assigned click."""
    cutoff = _timestamp(as_of, date_is_end=True)
    clicks: dict[tuple[str, str], list[datetime]] = {}
    downloads: list[dict] = []
    for event in events:
        if event.get("cohort_id") != cohort_id or event.get("event_time") is None:
            continue
        when = _timestamp(event["event_time"])
        if when > cutoff:
            continue
        if event.get("kind") == "click" and event.get("assigned_ad"):
            clicks.setdefault((event["person_id"], event["assigned_ad"]), []).append(when)
        elif event.get("kind") == "download":
            downloads.append({**event, "when": when})
    qualified: set[str] = set()
    for download in sorted(downloads, key=lambda x: (x["when"], x["person_id"])):
        if not download.get("person_id") or not download.get("intended_guide") or not download.get("pdf_delivered"):
            continue
        for click in clicks.get((download["person_id"], download.get("assigned_ad")), ()):
            if click <= download["when"] <= click + timedelta(hours=48):
                qualified.add(download["person_id"])
                break
    return qualified


def cost_per_unique_download(spend_usd: Decimal, events: Iterable[dict], *, as_of: str, cohort_id: str) -> Decimal | None:
    people = qualifying_unique_people(events, as_of=as_of, cohort_id=cohort_id)
    if not people:
        return None
    return spend_usd / Decimal(len(people))


def cost_per_unique_download_from_sqlite(db_path, spend_usd: Decimal, *, as_of: str, cohort_id: str) -> Decimal | None:
    """Production calculator entry point for an isolated click/download source relation."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        events = [dict(row) for row in con.execute(
            "SELECT kind, person_id, assigned_ad, intended_guide, pdf_delivered, cohort_id, event_time "
            "FROM synthetic_events ORDER BY event_time, event_id"
        )]
    finally:
        con.close()
    return cost_per_unique_download(spend_usd, events, as_of=as_of, cohort_id=cohort_id)


def spend_from_delivery_sqlite(db_path, delivery_ids: Iterable[str], *, as_of: str) -> Decimal:
    ids = tuple(delivery_ids)
    if not ids:
        return Decimal("0")
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT delivery_id, delivery_date, spend_usd FROM delivery_report WHERE delivery_id IN (" + ",".join("?" for _ in ids) + ")", ids)
        return sum((Decimal(str(spend)) for _id, delivery_date, spend in rows if delivery_date <= as_of and spend is not None), Decimal("0"))
    finally:
        con.close()


def secondary_rate_from_sqlite(db_path, metric: str, delivery_ids: Iterable[str], *, as_of: str) -> Decimal | None:
    ids = tuple(delivery_ids)
    if not ids:
        return None
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT numerator, denominator, reported_on, settles_on FROM secondary_reports WHERE metric=? AND delivery_id IN (" + ",".join("?" for _ in ids) + ")", (metric, *ids))
        numer = denom = 0
        for numerator, denominator, reported_on, settles_on in rows:
            if reported_on and reported_on <= as_of and settles_on and settles_on <= as_of and numerator is not None and denominator:
                numer += numerator; denom += denominator
        return (Decimal(numer) / Decimal(denom) * Decimal("100")) if denom else None
    finally:
        con.close()
