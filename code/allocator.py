from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from metrics import CandidatePerformance
from models import AllocationItem, MarketingRequest, ScopeRef


@dataclass
class AllocationResult:
    allocations: list[AllocationItem]
    unallocated_budget_usd: float | int
    selected_candidates: list[CandidatePerformance]
    rejected_reasons: dict[tuple[str, str], str]


def _clean_num(val: float) -> float | int:
    r = round(val, 2)
    if abs(r - round(r)) < 1e-9:
        return int(round(r))
    return r


def allocate_budget(
    req: MarketingRequest, candidates: list[CandidatePerformance]
) -> AllocationResult:
    rejected: dict[tuple[str, str], str] = {}
    eligible_pool: list[CandidatePerformance] = []

    for c in candidates:
        key = (c.ad_id, c.scope_id)
        if not c.scope.is_eligible:
            rejected[key] = "scope_ineligible"
            continue
        if c.active_limit is not None:
            if c.active_limit.max_spend_usd is not None and c.active_limit.max_spend_usd <= 0:
                rejected[key] = f"ad_limit_zero ({c.active_limit.limit_id})"
                continue
            if c.active_limit.remaining_capacity is not None and c.active_limit.remaining_capacity <= 0:
                rejected[key] = f"ad_capacity_zero ({c.active_limit.limit_id})"
                continue
        if c.primary.status not in ("confirmed", "projected") or c.primary.value is None:
            rejected[key] = f"primary_{c.primary.status}"
            continue
        if c.secondary.status != "confirmed" or c.secondary.meets_limit is not True:
            rejected[key] = f"secondary_{c.secondary.status}_or_failed"
            continue
        if req.objective == "net_value":
            if c.is_full_budget_reservation:
                if c.primary.value <= 0:
                    rejected[key] = "negative_or_zero_projected_net_value"
                    continue
            else:
                if c.expected_net_per_dollar is not None and c.expected_net_per_dollar <= 0:
                    rejected[key] = "non_positive_net_contribution_per_dollar"
                    continue
                if c.primary.value <= 0:
                    rejected[key] = "non_positive_net_value"
                    continue
        eligible_pool.append(c)

    # Sort eligible pool according to objective
    if req.objective == "cost_per_outcome":
        eligible_pool.sort(
            key=lambda c: (
                c.primary.value if c.primary.value is not None else float("inf"),
                -(c.qualifying_outcomes or 0),
                c.ad_id,
                c.scope_id,
            )
        )
    elif req.objective == "max_confirmed_outcomes":
        eligible_pool.sort(
            key=lambda c: (
                -(c.qualifying_outcomes or 0),
                (c.total_spend_usd / c.qualifying_outcomes)
                if (c.qualifying_outcomes and c.qualifying_outcomes > 0)
                else float("inf"),
                c.ad_id,
                c.scope_id,
            )
        )
    else:  # net_value
        eligible_pool.sort(
            key=lambda c: (
                -(c.primary.value if c.is_full_budget_reservation else (c.expected_net_per_dollar or 0.0)),
                -(c.primary.value or 0.0),
                c.ad_id,
                c.scope_id,
            )
        )

    remaining_budget = float(req.budget_usd)
    scope_used: dict[str, float] = defaultdict(float)
    allocations: list[AllocationItem] = []
    selected: list[CandidatePerformance] = []

    is_reservation_case = any(c.is_full_budget_reservation for c in eligible_pool)

    for c in eligible_pool:
        if remaining_budget <= 1e-9:
            break

        scope_cap = (
            float(c.scope.max_spend_usd)
            if c.scope.max_spend_usd is not None
            else float(req.budget_usd)
        )
        scope_rem = max(0.0, scope_cap - scope_used[c.scope_id])

        ad_cap = (
            float(c.active_limit.max_spend_usd)
            if (c.active_limit is not None and c.active_limit.max_spend_usd is not None)
            else scope_rem
        )

        if is_reservation_case and c.is_full_budget_reservation:
            res_price = float(c.reservation_price_usd or req.budget_usd)
            if res_price <= min(remaining_budget, scope_rem, ad_cap) + 1e-9:
                alloc_amt = _clean_num(res_price)
                allocations.append(
                    AllocationItem(
                        ad_variant_id=c.ad_id,
                        scope=ScopeRef(scope_id=c.scope_id),
                        allocation_usd=alloc_amt,
                    )
                )
                selected.append(c)
                remaining_budget -= float(alloc_amt)
                scope_used[c.scope_id] += float(alloc_amt)
                break  # At most one full-budget alternative
            continue

        alloc = min(remaining_budget, scope_rem, ad_cap)
        if alloc <= 1e-9:
            continue

        alloc_amt = _clean_num(alloc)
        allocations.append(
            AllocationItem(
                ad_variant_id=c.ad_id,
                scope=ScopeRef(scope_id=c.scope_id),
                allocation_usd=alloc_amt,
            )
        )
        selected.append(c)
        remaining_budget -= float(alloc_amt)
        scope_used[c.scope_id] += float(alloc_amt)

    unallocated = _clean_num(max(0.0, req.budget_usd - sum(float(a.allocation_usd) for a in allocations)))
    return AllocationResult(
        allocations=allocations,
        unallocated_budget_usd=unallocated,
        selected_candidates=selected,
        rejected_reasons=rejected,
    )
