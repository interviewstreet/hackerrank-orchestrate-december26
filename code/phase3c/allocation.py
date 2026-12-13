from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable


@dataclass(frozen=True)
class ExecutableCandidate:
    ad_id: str
    scope_id: str
    primary_value: Decimal
    direction: str
    comparable_group: str
    primary_status: str
    primary_settled: bool
    secondary_required: bool
    secondary_meets_limit: bool | None
    evidence_refs: tuple[str, ...]
    scope_max_spend_usd: Decimal
    ad_max_spend_usd: Decimal
    ad_capacity_usd: Decimal | None


@dataclass(frozen=True)
class AllocationResult:
    allocations: tuple[dict, ...]
    unallocated_budget_usd: Decimal
    reason: str


def allocate_budget(budget_usd: Decimal, candidates: Iterable[ExecutableCandidate]) -> AllocationResult:
    """Fund only a unique best, comparable, settled, fully constrained candidate.

    The function intentionally avoids splitting between ties. A caller must only
    supply ``ad_capacity_usd`` after the source has established that capacity is
    denominated in USD. Unknown capacity is an exclusion, not zero.
    """
    if not budget_usd.is_finite() or budget_usd < 0:
        raise ValueError("budget must be a finite nonnegative Decimal")
    eligible: dict[tuple[str, str], ExecutableCandidate] = {}
    duplicate_pairs: set[tuple[str, str]] = set()
    for candidate in candidates:
        if not candidate.ad_id or not candidate.scope_id:
            continue
        if not isinstance(candidate.primary_value, Decimal) or not candidate.primary_value.is_finite():
            continue
        if candidate.primary_status != "confirmed" or not candidate.primary_settled:
            continue
        if candidate.secondary_required and candidate.secondary_meets_limit is not True:
            continue
        if not candidate.evidence_refs or any(not isinstance(ref, str) or not ref.strip() for ref in candidate.evidence_refs) or not candidate.comparable_group:
            continue
        if candidate.direction not in {"minimize", "maximize"}:
            continue
        caps = (candidate.scope_max_spend_usd, candidate.ad_max_spend_usd, candidate.ad_capacity_usd)
        if any(not isinstance(cap, Decimal) or not cap.is_finite() or cap <= 0 for cap in caps):
            continue
        key = (candidate.scope_id, candidate.ad_id)
        if key in eligible and eligible[key] != candidate:
            duplicate_pairs.add(key)
        else:
            eligible[key] = candidate
    for key in duplicate_pairs:
        eligible.pop(key, None)

    if not eligible:
        return AllocationResult((), budget_usd, "No candidate passed metric, secondary-limit, lineage, and USD-capacity gates.")
    groups = {candidate.comparable_group for candidate in eligible.values()}
    if len(groups) != 1:
        return AllocationResult((), budget_usd, "Eligible metric observations are not in one comparable group.")
    directions = {candidate.direction for candidate in eligible.values()}
    if len(directions) != 1:
        return AllocationResult((), budget_usd, "Eligible metric observations have inconsistent optimization directions.")

    if next(iter(directions)) == "maximize":
        best_value = max(candidate.primary_value for candidate in eligible.values())
    else:
        best_value = min(candidate.primary_value for candidate in eligible.values())
    best = [candidate for candidate in eligible.values() if candidate.primary_value == best_value]
    if len(best) != 1:
        return AllocationResult((), budget_usd, "Top comparable performance is tied; no arbitrary split or tie-break allocation was made.")
    candidate = best[0]
    capacity = min(candidate.scope_max_spend_usd, candidate.ad_max_spend_usd, candidate.ad_capacity_usd)
    amount = min(budget_usd, capacity)
    if amount <= 0:
        return AllocationResult((), budget_usd, "The uniquely best candidate has no positive verified USD allocation capacity.")
    item = {"ad_variant_id": candidate.ad_id, "scope": {"scope_id": candidate.scope_id},
            "allocation_usd": float(amount)}
    return AllocationResult((item,), budget_usd - amount,
                            "Funded the unique best candidate on comparable, confirmed and settled primary evidence, "
                            "a passing secondary check, and verified USD constraints.")
