from __future__ import annotations

from decimal import Decimal

from phase3c.allocation import ExecutableCandidate


def build_executable_candidates(request, package, candidates, primary_eval, secondary_eval):
    """Turn screened source-backed candidates into allocator inputs only after metric gates pass."""
    if (not primary_eval.calculable or not getattr(primary_eval, "settled", False)
            or (secondary_eval is not None and (not secondary_eval.calculable
                                                 or not getattr(secondary_eval, "settled", False)))):
        return []
    direction = getattr(primary_eval, "direction", None) or "minimize"
    comparable_group = getattr(primary_eval, "comparable_group", None) or f"{request.campaign_id}:{request.objective}:{request.as_of}"
    outcomes = [r for r in package.outcomes if r.metric_name == request.success_event
                and r.raw.get("reported_on") and r.raw["reported_on"] <= str(request.as_of)]
    refs = tuple(sorted({r.source_id for r in outcomes} | {d.source_id for d in package.deliveries}))
    if not refs:
        return []
    executable = []
    for candidate in candidates:
        limit = candidate.limit
        capacity_unit = (limit.get("remaining_capacity_unit") or "").strip().upper()
        if capacity_unit != "USD":
            continue
        executable.append(ExecutableCandidate(
            ad_id=candidate.ad_id,
            scope_id=candidate.scope["scope_id"],
            primary_value=primary_eval.value,
            direction=direction,
            comparable_group=comparable_group,
            primary_status=primary_eval.status,
            primary_settled=bool(getattr(primary_eval, "settled", False)),
            secondary_required=secondary_eval is not None,
            secondary_meets_limit=(secondary_eval.meets_limit if secondary_eval is not None else None),
            evidence_refs=refs + (limit["limit_id"],),
            scope_max_spend_usd=Decimal(str(candidate.scope["max_spend_usd"])),
            ad_max_spend_usd=Decimal(str(limit["max_spend_usd"])),
            ad_capacity_usd=Decimal(str(limit["remaining_capacity"])),
        ))
    return executable
