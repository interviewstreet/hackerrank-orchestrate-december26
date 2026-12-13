"""One analysis per kind of request. `run` picks the one the readers chose and falls back safely."""

import sys
import traceback
from pathlib import Path

from .audits import h_audit, h_bounds, h_discrepancy, h_pooling, h_reconcile
from .bookings import h_blocks, h_options, h_priced, h_unit_value
from .ideas import h_benchmark, h_brief
from .placements import h_crop, h_cue, h_handoff, looks_needed
from .reviews import h_credit, h_language, h_launch, h_review
from .spending import h_breakdown, h_capacity, h_commit, h_deck, h_general, h_shared, h_split
from .comparisons import analyzed
from .plan import Plan

__all__ = ["HANDLERS", "Plan", "analyzed", "looks_needed", "run"]

HANDLERS = {
    "breakdown": h_breakdown,
    "minimum_outcomes": h_commit,
    "planning_deck": h_deck,
    "current_capacity": h_capacity,
    "past_reference": h_benchmark,
    "peer_reference": lambda p: h_benchmark(p, peer=p.ask["peer_brand"]),
    "single_edit_claim": h_credit,
    "ab_review": h_review,
    "launch_review": h_launch,
    "placement_cue": h_cue,
    "shared_cap": h_shared,
    "draft_question": h_split,
    "signed_unit_value": h_unit_value,
    "fixed_options": h_options,
    "address_check": h_crop,
    "language_test": h_language,
    "bounded_rate": h_bounds,
    "new_still_brief": h_brief,
    "signed_reconciliation": h_reconcile,
    "reported_discrepancy": h_discrepancy,
    "fixed_block": h_blocks,
    "audited_share": h_audit,
    "priced_test": h_priced,
    "placement_handoff": h_handoff,
    "assignment_audit": h_pooling,
    "general": h_general,
}


reported = set()
MISSING = (KeyError, IndexError, StopIteration, ValueError)  # the case lacks a record or fact the analysis needs
BROKEN = (TypeError, AttributeError, UnboundLocalError)  # more likely a mistake in our code


def where(e):
    """File and line of the last frame, for the trace."""
    last = traceback.extract_tb(e.__traceback__)[-1]
    return f"{Path(last.filename).name}:{last.lineno}"


def run(new_plan, reading, context):
    """Run the analysis the readers chose. If the case lacks what it needs, try the next reading, then the general analysis.

    A crash that looks like a code mistake also falls back, so the client still gets a plan. It is written to the trace as
    `code_error` and printed, and monitor.py warns about even one.
    """
    tried, errors = [], []
    for intent in dict.fromkeys(reading["intents"] + ["general"]):
        p = new_plan()
        mark = len(p.trace)
        p.ask = reading["facts"]
        p.note(
            "route",
            intent=intent,
            votes=reading["votes"],
            context=context,
            reading=reading["reading"],
            facts=reading["facts"],
            facts_filled_by_pattern=reading["filled"],
            **({"signed_condition_enforced": reading["enforced"]} if reading.get("enforced") else {}),
            **({"could_not_run": tried} if tried else {}),
            **({"code_error": errors} if errors else {}),
        )
        try:
            HANDLERS[intent](p)
            return p
        except MISSING + BROKEN as e:
            if isinstance(e, BROKEN):
                errors.append(f"{intent}: {type(e).__name__} at {where(e)}: {e}")
                if errors[-1] not in reported:  # an analysis can run more than once for a case
                    reported.add(errors[-1])
                    print(f"CODE ERROR in {p.req['case_id']}: {errors[-1]}", file=sys.stderr)
            tried = tried + [f"{intent} ({type(e).__name__})"]
            del p.trace[mark:]
    raise RuntimeError(f"no analysis could run for {p.req['case_id']}: {tried}")
