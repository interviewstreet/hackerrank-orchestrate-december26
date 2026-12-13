from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Iterable


def qualifying_unique_people(events: Iterable[dict], *, as_of: str, cohort_id: str) -> set[str]:
    """Count first intended-guide delivery per person within 48h of an assigned click."""
    cutoff = datetime.fromisoformat(as_of)
    clicks: dict[tuple[str, str], list[datetime]] = {}
    downloads: list[dict] = []
    for event in events:
        if event.get("cohort_id") != cohort_id or event.get("event_time") is None:
            continue
        when = datetime.fromisoformat(event["event_time"])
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
