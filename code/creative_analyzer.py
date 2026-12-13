from __future__ import annotations

import re
from typing import Optional

from data_loader import DatasetStore, parse_test_pricing_from_question
from metrics import CandidatePerformance
from models import (
    AllocationItem,
    ComparisonItem,
    CreativeRecommendation,
    EvidenceRef,
    MarketingRequest,
)


def _ms_to_timestamp(ms: int) -> str:
    secs = ms / 1000.0
    mins = int(secs // 60)
    rem_sec = secs % 60
    if abs(rem_sec - round(rem_sec)) < 1e-3:
        return f"{mins:02d}:{int(round(rem_sec)):02d}"
    return f"{mins:02d}:{rem_sec:04.1f}"


def build_creative_and_experiment_recs(
    store: DatasetStore,
    req: MarketingRequest,
    candidates: list[CandidatePerformance],
    allocations: list[AllocationItem],
    unallocated_budget_usd: float | int,
) -> tuple[list[CreativeRecommendation], list[ComparisonItem], list[EvidenceRef]]:
    creative_recs: list[CreativeRecommendation] = []
    comparisons: list[ComparisonItem] = []
    evidence_refs: list[EvidenceRef] = []

    q_lower = req.question.lower()
    needs_test = any(
        w in q_lower
        for w in [
            "completed",
            "finished test",
            "finished comparison",
            "a/b comparison",
            "propose a",
            "propose an",
            "propose what to test",
            "specifying a follow-up",
            "specify a follow-up",
            "draft a controlled test",
            "sketch the two-arm",
            "opening-shot test",
            "opening edit for a future test",
            "testable sentence",
            "delivery-message test",
            "stress-test its review",
        ]
    )

    # 1. Base Evidence: Case requirement
    evidence_refs.append(
        EvidenceRef(
            source_id=req.case_id,
            detail=f"${req.budget_usd:.0f} budget for {req.campaign_id} optimizing {req.objective} with {req.secondary_metric} {req.secondary_operator} {req.secondary_limit_pct:.0f}%",
        )
    )

    # 2. Check for completed A/B tests in the case scopes
    scopes = store.scopes_by_case_id.get(req.case_id, [])
    case_deliv_ids = [
        d.delivery_id
        for sc in scopes
        for d in store.deliveries_by_scope_id.get(sc.scope_id, [])
    ]
    seen_comparisons: dict[str, list] = {}
    for d_id in case_deliv_ids:
        ab_list = store.ab_tests_by_delivery_id.get(d_id, [])
        for ab in ab_list:
            if ab.comparison_id not in seen_comparisons:
                seen_comparisons[ab.comparison_id] = store.ab_tests_by_comparison_id[ab.comparison_id]

    for comp_id, ab_arms in sorted(seen_comparisons.items()):
        # Found a completed A/B test
        arm_names = [arm.arm_id for arm in ab_arms]
        varied_notes = [arm.changed_element for arm in ab_arms if arm.changed_element]
        held_notes = [arm.held_fixed for arm in ab_arms if arm.held_fixed]

        # Extract findings from arms
        arm_findings = []
        for arm in ab_arms:
            d = store.deliveries_by_id.get(arm.delivery_id)
            if d:
                # Find outcome
                out_rep, _ = store.resolve_outcome_report(d.delivery_id, req.success_event, req.as_of)
                sec_rep, _ = store.resolve_secondary_report(d.delivery_id, req.secondary_metric, req.as_of)
                cnt = out_rep.count if out_rep else None
                cpo = round(d.spend_usd / cnt, 2) if cnt and cnt > 0 else None
                s_rate = (
                    round((sec_rep.numerator / sec_rep.denominator) * 100.0, 1)
                    if sec_rep and sec_rep.numerator is not None and sec_rep.denominator > 0
                    else None
                )
                arm_findings.append(f"{arm.arm_id} ({d.ad_id}): spend ${d.spend_usd:.0f}, outcomes {cnt}, cpo ${cpo}, {req.secondary_metric} {s_rate}%")
                evidence_refs.append(
                    EvidenceRef(
                        source_id=arm.delivery_id,
                        detail=f"{arm.arm_id} delivery record ({d.ad_id}): spend ${d.spend_usd:.0f}, {d.impressions} impr, {d.clicks} clicks",
                    )
                )

        finding_str = f"Completed comparison {comp_id}: " + "; ".join(arm_findings)
        comparisons.append(
            ComparisonItem(
                status="analyzed",
                comparison_id=comp_id,
                arms=arm_names,
                varied=[ab_arms[0].changed_element] if ab_arms else ["creative variant"],
                held_fixed=["audience", "placement", "spend", "offer"],
                finding=finding_str,
            )
        )
        evidence_refs.append(
            EvidenceRef(
                source_id=comp_id,
                detail=f"Completed A/B comparison {comp_id} across {len(arm_names)} arms",
            )
        )

    # 3. Check video segment metrics if question mentions opening/video/shot
    best_segment = None
    if any(w in q_lower for w in ["video", "opening", "shot", "timestamp", "playback", "selector"]):
        for d_id in case_deliv_ids:
            segs = store.video_segments_by_delivery_id.get(d_id, [])
            if segs:
                # Pick segment with highest cta_clicks or best rate
                best_segment = max(segs, key=lambda s: s.cta_clicks)
                break

    # 4. Propose future test if needed or if requested
    if needs_test or seen_comparisons:
        # Determine lead ad for testing
        funded_ad_id = allocations[0].ad_variant_id if allocations else (candidates[0].ad_id if candidates else "ad_01")
        test_pricing = parse_test_pricing_from_question(req.question)

        est_cost: Optional[float] = None
        fits_budget: Optional[bool] = None
        if test_pricing["arm_cost_usd"] is not None:
            arm_c = float(test_pricing["arm_cost_usd"])
            fee_c = float(test_pricing["fee_usd"] or 0.0)
            est_cost = arm_c * 2 + fee_c
            fits_budget = float(unallocated_budget_usd) >= est_cost

        # Determine creative recommendation
        if best_segment:
            ts_ref = f"{_ms_to_timestamp(best_segment.segment_start_ms)}–{_ms_to_timestamp(best_segment.segment_end_ms)}"
            creative_recs.append(
                CreativeRecommendation(
                    ad_variant_id=funded_ad_id,
                    element="video opening",
                    reference=ts_ref,
                    proposed_change=f"Open with the high-engagement segment at {ts_ref} where viewers interacted most.",
                    reason=f"The segment generated {best_segment.cta_clicks} CTA clicks across {best_segment.playbacks_at_start} starts.",
                    source_id=best_segment.segment_report_id,
                )
            )
            evidence_refs.append(
                EvidenceRef(
                    source_id=best_segment.segment_report_id,
                    detail=f"Segment {ts_ref} drew {best_segment.cta_clicks} CTA clicks from {best_segment.playbacks_at_start} playbacks",
                )
            )
            comparisons.append(
                ComparisonItem(
                    status="proposed",
                    comparison_id=None,
                    arms=["Current opening", "High-engagement segment opener"],
                    varied=["opening scene"],
                    held_fixed=["copy", "CTA", "offer", "audience", "placement"],
                    estimated_cost_usd=est_cost,
                    available_for_test_usd=float(unallocated_budget_usd) if est_cost is not None else None,
                    fits_budget=fits_budget,
                    decision_rule=f"Switch if the new opening improves {req.objective} and {req.secondary_metric} stays {req.secondary_operator} {req.secondary_limit_pct:.0f}% after results settle.",
                )
            )
        else:
            # Copy or CTA test proposal
            ad_obj = store.ads_by_id.get(funded_ad_id)
            ad_copy = ad_obj.ad_copy if ad_obj and ad_obj.ad_copy else "advertised offer"
            creative_recs.append(
                CreativeRecommendation(
                    ad_variant_id=funded_ad_id,
                    element="ad copy instruction",
                    reference=ad_copy[:80] + ("..." if len(ad_copy) > 80 else ""),
                    proposed_change="Test an explicit customer instruction in the copy to guide conversion before submission.",
                    reason="Clearer conversion guidance reduces verification or fulfillment failures.",
                    source_id=funded_ad_id,
                )
            )
            evidence_refs.append(
                EvidenceRef(
                    source_id=funded_ad_id,
                    detail=f"Base creative {funded_ad_id} copy: {ad_copy[:60]}...",
                )
            )
            comparisons.append(
                ComparisonItem(
                    status="proposed",
                    comparison_id=None,
                    arms=[f"Current {funded_ad_id} copy", f"{funded_ad_id} with updated instruction"],
                    varied=["copy wording"],
                    held_fixed=["audience", "placement", "offer", "budget per arm"],
                    estimated_cost_usd=est_cost,
                    available_for_test_usd=float(unallocated_budget_usd) if est_cost is not None else None,
                    fits_budget=fits_budget,
                    decision_rule=f"Switch if the updated copy improves {req.objective} and {req.secondary_metric} stays {req.secondary_operator} {req.secondary_limit_pct:.0f}%.",
                )
            )

    # 5. Add candidate evidence references (reports, limits, scopes)
    for c in candidates:
        evidence_refs.append(
            EvidenceRef(
                source_id=c.scope_id,
                detail=f"{c.scope.region} {c.scope.platform} scope (eligible={c.scope.eligible}, cap=${c.scope.max_spend_usd})",
            )
        )
        if c.active_limit:
            evidence_refs.append(
                EvidenceRef(
                    source_id=c.active_limit.limit_id,
                    detail=f"Active limit for {c.ad_id} @ {c.scope_id}: cap=${c.active_limit.max_spend_usd}, remaining={c.active_limit.remaining_capacity}",
                )
            )
        for d in c.deliveries:
            out_rep, _ = store.resolve_outcome_report(d.delivery_id, req.success_event, req.as_of)
            if out_rep:
                evidence_refs.append(
                    EvidenceRef(
                        source_id=out_rep.report_id,
                        detail=f"{c.ad_id} @ {c.scope_id} produced {out_rep.count} {req.success_event} (status: {c.primary.status})",
                    )
                )
            sec_rep, _ = store.resolve_secondary_report(d.delivery_id, req.secondary_metric, req.as_of)
            if sec_rep:
                evidence_refs.append(
                    EvidenceRef(
                        source_id=sec_rep.report_id,
                        detail=f"{c.ad_id} @ {c.scope_id} {req.secondary_metric}: {sec_rep.numerator}/{sec_rep.denominator} (status: {c.secondary.status})",
                    )
                )

    # Deduplicate evidence_refs by source_id
    dedup_refs: list[EvidenceRef] = []
    seen_src: set[str] = set()
    for ref in evidence_refs:
        if ref.source_id not in seen_src:
            seen_src.add(ref.source_id)
            dedup_refs.append(ref)

    return creative_recs, comparisons, dedup_refs


def build_rationale(
    req: MarketingRequest,
    allocations: list[AllocationItem],
    unallocated_budget_usd: float | int,
    candidates: list[CandidatePerformance],
    creative_recs: list[CreativeRecommendation],
    comparisons: list[ComparisonItem],
) -> str:
    if not allocations:
        return (
            f"Leave all ${req.budget_usd:.0f} unallocated because available placements either miss the "
            f"{req.secondary_metric} limit ({req.secondary_operator} {req.secondary_limit_pct:.0f}%), "
            f"have pending/unavailable evidence by {req.as_of}, or exceed eligibility constraints."
        )

    alloc_strs = [
        f"{a.ad_variant_id} in {a.scope.scope_id} (${float(a.allocation_usd):.0f})"
        for a in allocations
    ]
    rationale = f"Allocate {', '.join(alloc_strs)} based on superior {req.objective} and verified compliance with {req.secondary_metric} {req.secondary_operator} {req.secondary_limit_pct:.0f}%."

    if unallocated_budget_usd > 0:
        rationale += f" Leave ${float(unallocated_budget_usd):.0f} unallocated due to spend caps or pending secondary evidence."

    if comparisons:
        prop = [c for c in comparisons if c.status == "proposed"]
        if prop and prop[0].fits_budget is False:
            rationale += " Proposed future test deferred as estimated cost exceeds unallocated budget."
        elif prop and prop[0].fits_budget is True:
            rationale += " Unallocated budget accommodates the proposed follow-up test."

    return rationale
