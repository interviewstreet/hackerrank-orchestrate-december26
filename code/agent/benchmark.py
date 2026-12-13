"""Checks whether a report named in a request can be used as a benchmark.

A request can name another advertiser's report or an older client report. Both are only
useful if they measured the same thing, in the same way, for the same people.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from .data import Case, DatasetError
from .performance import CONFIRMED, PARTIAL, Count, Result

DELIVERY_ID = re.compile(r"\bdelivery_\d+\b")
WINDOW = re.compile(r"\s*Reporting window (\d{4}-\d\d-\d\d) through (\d{4}-\d\d-\d\d)\.?\s*")
PLACE = ("country", "region", "audience", "platform", "channel", "device", "os", "language", "age_band")


@dataclass(frozen=True)
class Check:
    """One comparison between the named report and the client's own report."""

    what: str
    same: bool
    reference: str
    client: str


@dataclass(frozen=True)
class Benchmark:
    reference: Result
    client: Result | None  # the client's own report that it was compared with
    is_peer: bool
    asked_about_peer: bool
    checks: tuple[Check, ...]

    @property
    def usable_for_engagement(self) -> bool:
        """The action, window, time, audience and placement must all match, and the data must be complete."""
        needed = [check for check in self.checks if check.what != "qualifying outcome"]
        return self.client is not None and self.is_peer == self.asked_about_peer and all(c.same for c in needed)

    @property
    def usable_for_goal(self) -> bool:
        """A cost per outcome also needs the same, confirmed, qualifying outcome."""
        return self.usable_for_engagement and all(check.same for check in self.checks)


def _window(count: Count) -> tuple[str, str] | None:
    found = WINDOW.search(count.definition or "")
    return (found[1], found[2]) if found else None


def _action(count: Count) -> str:
    """What was counted, without the dates."""
    meaning = WINDOW.sub("", count.definition or "").strip()
    return f"{count.event}: {meaning}" if meaning else count.event


def _days(window: tuple[str, str]) -> int:
    return (date.fromisoformat(window[1]) - date.fromisoformat(window[0])).days + 1


def _measured(result: Result) -> Count | None:
    """The engagement count that states its own reporting window."""
    return next((count for count in result.steps if _window(count)), None)


def named_deliveries(case: Case) -> list[str]:
    return list(dict.fromkeys(DELIVERY_ID.findall(case.request["question"])))


def check_benchmark(case: Case, results: Sequence[Result], peers: Sequence[Result]) -> list[Benchmark]:
    """Agent tool: compare each report named in the request with the client's own current report."""
    known = {row.delivery_id: row for row in (*results, *peers)}
    # A request that names the other advertiser expects that advertiser's report.
    asks_about_peer = any(item.ad["brand"] in case.request["question"] for item in case.peers)
    found = []
    for delivery_id in named_deliveries(case):
        if delivery_id not in known:
            raise DatasetError(f"{case.id} names {delivery_id}, which is unknown or not published yet")
        reference = known[delivery_id]
        own = [row for row in results if row.can_be_funded and row.delivery_id != delivery_id and _measured(row)]
        client = own[0] if own else None
        checks = _compare(reference, client, case.request["success_event"]) if client else ()
        found.append(Benchmark(reference, client, reference.is_peer, asks_about_peer, tuple(checks)))
    return found


def _compare(reference: Result, client: Result, event: str) -> list[Check]:
    ours = _measured(client)
    theirs = _measured(reference)
    checks = []
    if theirs is None:
        checks.append(Check("measured action", False, "not reported", _action(ours)))
    else:
        (start, end), (our_start, our_end) = _window(theirs), _window(ours)
        checks += [
            Check("measured action", _action(theirs) == _action(ours), _action(theirs), _action(ours)),
            Check(
                "window length",
                _days((start, end)) == _days((our_start, our_end)),
                f"{_days((start, end))} days",
                f"{_days((our_start, our_end))} days",
            ),
            Check("dates", (start, end) == (our_start, our_end), f"{start} to {end}", f"{our_start} to {our_end}"),
            Check(
                "complete data",
                theirs.status != PARTIAL,
                "partial" if theirs.status == PARTIAL else "complete",
                "partial" if ours.status == PARTIAL else "complete",
            ),
        ]
    for name in PLACE:
        before, after = reference.scope[name], client.scope[name]
        checks.append(Check(name, before == after, str(before), str(after)))
    settled = reference.outcome.status == CONFIRMED
    counted = reference.outcome.event if settled else "no confirmed result"
    checks.append(Check("qualifying outcome", settled and counted == event, counted, event))
    return checks
