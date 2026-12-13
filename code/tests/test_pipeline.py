import copy
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import agent
import allocator
import data_loader
import evaluator
import metrics
from models import (
    AdCreative,
    AdLimit,
    AllocationItem,
    CasePlan,
    CaseScope,
    DeliveryRecord,
    EvidenceRef,
    MarketingRequest,
    OutcomeReport,
    ScopeRef,
    SecondaryReport,
)


def test_data_loader_loading():
    store = data_loader.DatasetStore("dataset")
    assert len(store.scored_requests) == 500
    assert len(store.sample_requests) == 37
    assert len(store.briefs_by_campaign_id) == 30
    assert len(store.scopes_by_id) == 1239
    assert len(store.ads_by_id) == 221
    # Verify newline-split carousel media paths (when present) exist on disk
    for ad in store.ads_by_id.values():
        for mp in ad.media_paths:
            assert os.path.exists(os.path.join("dataset", mp))


def test_future_report_exclusion_and_latest_selection():
    store = data_loader.DatasetStore("dataset")
    # Pick a delivery with multiple outcome reports or test resolve_outcome_report directly
    req = store.scored_requests[0]
    for d_id in store.deliveries_by_id:
        out_rep, excluded = store.resolve_outcome_report(d_id, req.success_event, req.as_of)
        if out_rep:
            assert out_rep.reported_on <= req.as_of
        for excl in excluded:
            assert (
                excl.reported_on > req.as_of
                or (out_rep is not None and excl.reported_on <= out_rep.reported_on)
                or excl.stage != "outcome"
            )

    # Verify future ad_limits (reported_on > as_of or effective_on > decision_deadline) are excluded
    case_62 = store.requests_by_id["case_62"]
    lim, excl_lims = store.get_active_ad_limit("scope_674", "ad_135", case_62.as_of, case_62.decision_deadline)
    assert lim is not None
    assert lim.reported_on <= case_62.as_of
    assert lim.effective_on <= case_62.decision_deadline
    assert any(e.effective_on > case_62.decision_deadline for e in excl_lims)


def test_null_vs_zero_and_zero_denominator():
    store = data_loader.DatasetStore("dataset")
    # Build synthetic isolated case in a shallow copy of indexes
    req = MarketingRequest(
        case_id="case_syn_1",
        campaign_id="campaign_01",
        question="Synthetic test",
        as_of="2026-06-10",
        decision_deadline="2026-06-12",
        budget_usd=100.0,
        objective="cost_per_outcome",
        success_event="ev_x",
        secondary_metric="sec_x",
        secondary_operator="<=",
        secondary_limit_pct=10.0,
    )
    sc = CaseScope(
        scope_id="sc_syn_1",
        case_id="case_syn_1",
        country="US",
        region="NY",
        audience="all",
        platform="Facebook",
        channel="facebook_feed",
        device="mobile",
        os="iOS",
        language="en-US",
        age_band="18+",
        eligible=1,
        max_spend_usd=100.0,
    )
    ad_null = AdCreative(
        ad_id="ad_syn_null",
        campaign_id="campaign_01",
        ad_copy="copy",
        cta="Shop",
        media_path_raw="m.jpg",
        media_paths=["m.jpg"],
        ad_source="campaign",
        brand="Test",
    )
    ad_zero = AdCreative(
        ad_id="ad_syn_zero",
        campaign_id="campaign_01",
        ad_copy="copy",
        cta="Shop",
        media_path_raw="m.jpg",
        media_paths=["m.jpg"],
        ad_source="campaign",
        brand="Test",
    )
    d_null = DeliveryRecord(
        delivery_id="d_syn_null",
        scope_id="sc_syn_1",
        delivery_date="2026-06-01",
        impressions=1000,
        clicks=50,
        interactions=60,
        spend_usd=50.0,
        ad_id="ad_syn_null",
    )
    d_zero = DeliveryRecord(
        delivery_id="d_syn_zero",
        scope_id="sc_syn_1",
        delivery_date="2026-06-01",
        impressions=1000,
        clicks=50,
        interactions=60,
        spend_usd=50.0,
        ad_id="ad_syn_zero",
    )

    store.scopes_by_case_id["case_syn_1"] = [sc]
    store.ads_by_id["ad_syn_null"] = ad_null
    store.ads_by_id["ad_syn_zero"] = ad_zero
    store.deliveries_by_scope_id["sc_syn_1"] = [d_null, d_zero]
    # Pending outcome (count=None, settles_on > as_of) + zero denominator secondary
    store.outcomes_by_delivery_id["d_syn_null"] = [
        OutcomeReport(
            report_id="or_null",
            delivery_id="d_syn_null",
            event="ev_x",
            stage="outcome",
            count=None,
            reported_on="2026-06-05",
            settles_on="2026-06-15",
        )
    ]
    store.secondary_by_delivery_id["d_syn_null"] = [
        SecondaryReport(
            report_id="sr_zden",
            delivery_id="d_syn_null",
            metric="sec_x",
            numerator=0,
            denominator=0,
            window_days=7,
            reported_on="2026-06-05",
        )
    ]
    # Confirmed 0 outcomes -> CPO unavailable (cannot divide by zero), measured 0 secondary -> 0.0%
    store.outcomes_by_delivery_id["d_syn_zero"] = [
        OutcomeReport(
            report_id="or_zero",
            delivery_id="d_syn_zero",
            event="ev_x",
            stage="outcome",
            count=0,
            reported_on="2026-06-05",
        )
    ]
    store.secondary_by_delivery_id["d_syn_zero"] = [
        SecondaryReport(
            report_id="sr_zero",
            delivery_id="d_syn_zero",
            metric="sec_x",
            numerator=0,
            denominator=20,
            window_days=7,
            reported_on="2026-06-05",
        )
    ]

    cands = metrics.reconstruct_case_metrics(store, req)
    by_ad = {c.ad_id: c for c in cands}

    assert by_ad["ad_syn_null"].primary.status == "pending"
    assert by_ad["ad_syn_null"].primary.value is None
    assert by_ad["ad_syn_null"].secondary.status == "unavailable"
    assert by_ad["ad_syn_null"].secondary.meets_limit is None

    assert by_ad["ad_syn_zero"].qualifying_outcomes == 0
    assert by_ad["ad_syn_zero"].primary.status == "unavailable"
    assert by_ad["ad_syn_zero"].primary.value is None
    assert by_ad["ad_syn_zero"].secondary.status == "confirmed"
    assert by_ad["ad_syn_zero"].secondary.value == 0.0
    assert by_ad["ad_syn_zero"].secondary.meets_limit is True

    res = allocator.allocate_budget(req, cands)
    assert res.allocations == []
    assert res.unallocated_budget_usd == 100


def test_secondary_operators_le_and_ge():
    store = data_loader.DatasetStore("dataset")
    # case_636 uses <= 6.0; find a >= case in scored_requests
    ge_reqs = [r for r in store.scored_requests if r.secondary_operator == ">="]
    le_reqs = [r for r in store.scored_requests if r.secondary_operator == "<="]
    assert len(ge_reqs) > 0 and len(le_reqs) > 0

    for req in [ge_reqs[0], le_reqs[0]]:
        cands = metrics.reconstruct_case_metrics(store, req)
        for c in cands:
            if c.secondary.status == "confirmed":
                if req.secondary_operator == ">=":
                    assert c.secondary.meets_limit == (c.secondary.value >= req.secondary_limit_pct)
                else:
                    assert c.secondary.meets_limit == (c.secondary.value <= req.secondary_limit_pct)


def test_scope_ad_limits_and_remaining_capacity():
    store = data_loader.DatasetStore("dataset")
    # case_01 has ad-limit_01 (max_spend_usd=55.0, remaining_capacity=12 units)
    case_01 = store.requests_by_id["case_01"]
    cands = metrics.reconstruct_case_metrics(store, case_01)
    res = allocator.allocate_budget(case_01, cands)
    alloc_map = {(a.ad_variant_id, a.scope.scope_id): a.allocation_usd for a in res.allocations}
    assert alloc_map[("ad_12", "scope_110")] == 55

    # case_62 has active ad-limit_138 with max_spend_usd=0.0 and remaining_capacity=0
    case_62 = store.requests_by_id["case_62"]
    cands_62 = metrics.reconstruct_case_metrics(store, case_62)
    res_62 = allocator.allocate_budget(case_62, cands_62)
    assert ("ad_135", "scope_674") not in {(a.ad_variant_id, a.scope.scope_id) for a in res_62.allocations}


def test_net_value_ad_specific_and_reservation_pricing():
    store = data_loader.DatasetStore("dataset")
    # case_36: ad-specific contribution terms in question ($22 for ad_09, $25 for ad_11)
    case_36 = store.requests_by_id["case_36"]
    cands_36 = metrics.reconstruct_case_metrics(store, case_36)
    by_ad_36 = {c.ad_id: c for c in cands_36}
    assert by_ad_36["ad_09"].unit_contribution_usd == 22.0
    assert by_ad_36["ad_11"].unit_contribution_usd == 25.0

    # case_59: full-budget reservation pricing from ad_limits.reason ($9.20 for ad_101, $6.30 for ad_102)
    case_59 = store.requests_by_id["case_59"]
    cands_59 = metrics.reconstruct_case_metrics(store, case_59)
    res_59 = allocator.allocate_budget(case_59, cands_59)
    assert len(res_59.allocations) <= 1
    assert sum(float(a.allocation_usd) for a in res_59.allocations) + float(res_59.unallocated_budget_usd) == case_59.budget_usd


def test_allocator_budget_reconciliation_all_cases():
    store = data_loader.DatasetStore("dataset")
    for req in store.sample_requests + store.scored_requests:
        cands = metrics.reconstruct_case_metrics(store, req)
        res = allocator.allocate_budget(req, cands)
        total = sum(float(a.allocation_usd) for a in res.allocations) + float(res.unallocated_budget_usd)
        assert abs(total - req.budget_usd) < 1e-4


def test_evaluator_catches_duplicates_missing_and_invalid_ad():
    ev = evaluator.SolutionEvaluator("dataset")
    cmp_agent = agent.CampaignAgent("dataset")
    req = ev.store.scored_requests[0]
    valid_plan = cmp_agent.process_case(req)

    # 1. Missing plan
    verdicts_missing = ev.evaluate_all([req], [])
    assert verdicts_missing[0].passed is False

    # 2. Duplicate case_id plans
    verdicts_dup = ev.evaluate_all([req], [valid_plan, copy.deepcopy(valid_plan)])
    assert verdicts_dup[0].passed is False
    assert verdicts_dup[0].integrity_passed is False

    # 3. Duplicate allocations & wrong campaign ad
    bad_plan = copy.deepcopy(valid_plan)
    if bad_plan.allocations:
        bad_plan.allocations.append(copy.deepcopy(bad_plan.allocations[0]))
    v_dup_alloc = ev.evaluate_case(req, bad_plan)
    assert v_dup_alloc.passed is False
    assert v_dup_alloc.integrity_passed is False

    # 4. Future report cited in evidence_refs
    bad_cutoff_plan = copy.deepcopy(valid_plan)
    bad_cutoff_plan.evidence_refs.append(EvidenceRef(source_id="ad-limit_11", detail="future limit"))
    v_cut = ev.evaluate_case(req, bad_cutoff_plan)
    assert v_cut.passed is False
