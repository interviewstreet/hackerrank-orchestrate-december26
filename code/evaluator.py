from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from typing import Optional

from data_loader import DatasetStore
from metrics import reconstruct_case_metrics
from models import CasePlan, MarketingRequest


@dataclass
class CaseVerdict:
    case_id: str
    passed: bool
    retrieval_passed: bool
    cutoff_passed: bool
    metrics_passed: bool
    eligibility_passed: bool
    budget_passed: bool
    secondary_limit_passed: bool
    integrity_passed: bool
    evidence_passed: bool
    reasons: list[str]

    def to_markdown(self) -> str:
        status = "PASS" if self.passed else "FAIL"
        details = "; ".join(self.reasons) if self.reasons else "All checks passed."
        return f"- **{self.case_id}**: {status} — {details}"


class SolutionEvaluator:
    def __init__(self, dataset_dir: str = "dataset") -> None:
        self.store = DatasetStore(dataset_dir)
        # Pre-index report/limit/segment IDs for O(1) lookup
        self._limits_by_id = {
            lim.limit_id: lim
            for lims in self.store.limits_by_scope_ad.values()
            for lim in lims
        }
        self._outcomes_by_id = {
            o.report_id: o
            for reps in self.store.outcomes_by_delivery_id.values()
            for o in reps
        }
        self._secondary_by_id = {
            s.report_id: s
            for reps in self.store.secondary_by_delivery_id.values()
            for s in reps
        }
        self._segments_by_id = {
            v.segment_report_id: v
            for segs in self.store.video_segments_by_delivery_id.values()
            for v in segs
        }

    def evaluate_case(
        self,
        req: MarketingRequest,
        plan: CasePlan,
        duplicate_case_id: bool = False,
    ) -> CaseVerdict:
        reasons: list[str] = []
        retrieval_passed = True
        cutoff_passed = True
        metrics_passed = True
        eligibility_passed = True
        budget_passed = True
        secondary_limit_passed = True
        integrity_passed = True
        evidence_passed = True

        if duplicate_case_id:
            integrity_passed = False
            reasons.append(f"Duplicate plan found for case_id {req.case_id}")

        scopes = self.store.scopes_by_case_id.get(req.case_id, [])
        valid_scope_ids = {sc.scope_id for sc in scopes}
        valid_delivery_ids = {
            d.delivery_id
            for sc_id in valid_scope_ids
            for d in self.store.deliveries_by_scope_id.get(sc_id, [])
        }
        valid_comparison_ids = {
            ab.comparison_id
            for d_id in valid_delivery_ids
            for ab in self.store.ab_tests_by_delivery_id.get(d_id, [])
        }

        # 1. Integrity: Duplicate allocations & campaign/ad relationship validation
        alloc_pairs: list[tuple[str, str]] = []
        for alloc in plan.allocations:
            pair = (alloc.ad_variant_id, alloc.scope.scope_id)
            alloc_pairs.append(pair)
            ad = self.store.ads_by_id.get(alloc.ad_variant_id)
            if not ad:
                integrity_passed = False
                reasons.append(f"Unknown ad_variant_id {alloc.ad_variant_id} in allocations")
            else:
                if ad.campaign_id != req.campaign_id:
                    integrity_passed = False
                    reasons.append(
                        f"Ad {alloc.ad_variant_id} belongs to {ad.campaign_id}, not {req.campaign_id}"
                    )
                if ad.ad_source != "campaign":
                    integrity_passed = False
                    reasons.append(
                        f"Allocated ad {alloc.ad_variant_id} has ad_source={ad.ad_source} (must be campaign)"
                    )

        pair_counts = Counter(alloc_pairs)
        for pair, cnt in pair_counts.items():
            if cnt > 1:
                integrity_passed = False
                reasons.append(f"Duplicate allocation for {pair[0]} @ {pair[1]} ({cnt} times)")

        for dm in plan.decision_metrics:
            ad = self.store.ads_by_id.get(dm.ad_variant_id)
            if not ad or ad.campaign_id != req.campaign_id:
                integrity_passed = False
                reasons.append(
                    f"Decision metric ad {dm.ad_variant_id} invalid for campaign {req.campaign_id}"
                )

        # 2. Scope & Eligibility Check
        for alloc in plan.allocations:
            if float(alloc.allocation_usd) <= 0:
                budget_passed = False
                reasons.append(f"Non-positive allocation ${alloc.allocation_usd} for {alloc.ad_variant_id}")
            if alloc.scope.scope_id not in valid_scope_ids:
                eligibility_passed = False
                reasons.append(
                    f"Allocated scope {alloc.scope.scope_id} is not part of case {req.case_id}"
                )
            sc = self.store.scopes_by_id.get(alloc.scope.scope_id)
            if sc and not sc.is_eligible:
                eligibility_passed = False
                reasons.append(
                    f"Allocated scope {alloc.scope.scope_id} is ineligible (eligible={sc.eligible})"
                )

        # 3. Budget Reconciliation, Scope Caps, Ad Limits & Remaining Capacity (units)
        total_alloc = sum(float(a.allocation_usd) for a in plan.allocations)
        unalloc = float(plan.unallocated_budget_usd)
        reconciled = round(total_alloc + unalloc, 2)
        if abs(reconciled - req.budget_usd) > 1e-3:
            budget_passed = False
            reasons.append(
                f"Budget mismatch: allocated ({total_alloc}) + unallocated ({unalloc}) = {reconciled} != budget ({req.budget_usd})"
            )

        scope_totals: dict[str, float] = {}
        for alloc in plan.allocations:
            scope_totals[alloc.scope.scope_id] = scope_totals.get(alloc.scope.scope_id, 0.0) + float(
                alloc.allocation_usd
            )

        for sc_id, sc_spent in scope_totals.items():
            sc = self.store.scopes_by_id.get(sc_id)
            if sc and sc.max_spend_usd is not None and sc_spent > float(sc.max_spend_usd) + 1e-4:
                budget_passed = False
                reasons.append(
                    f"Total scope spend ${sc_spent} exceeds scope cap ${sc.max_spend_usd} for {sc_id}"
                )

        # Independent metric reconstruction for comparison & capacity checks
        expected_cands = reconstruct_case_metrics(self.store, req)
        expected_map = {(c.ad_id, c.scope_id): c for c in expected_cands}

        for alloc in plan.allocations:
            active_lim, _ = self.store.get_active_ad_limit(
                alloc.scope.scope_id, alloc.ad_variant_id, req.as_of, req.decision_deadline
            )
            if active_lim:
                if (
                    active_lim.max_spend_usd is not None
                    and float(alloc.allocation_usd) > float(active_lim.max_spend_usd) + 1e-4
                ):
                    budget_passed = False
                    reasons.append(
                        f"Allocation ${alloc.allocation_usd} exceeds ad limit cap ${active_lim.max_spend_usd} for {alloc.ad_variant_id} @ {alloc.scope.scope_id}"
                    )
                if active_lim.remaining_capacity is not None:
                    if active_lim.remaining_capacity <= 0:
                        budget_passed = False
                        reasons.append(
                            f"Allocated to {alloc.ad_variant_id} @ {alloc.scope.scope_id} despite remaining_capacity={active_lim.remaining_capacity}"
                        )
                    else:
                        # remaining_capacity is in fulfillment/outcome units, not USD
                        cand = expected_map.get((alloc.ad_variant_id, alloc.scope.scope_id))
                        if (
                            cand
                            and cand.primary.name == "cost_per_outcome"
                            and cand.primary.status == "confirmed"
                            and cand.primary.value
                            and cand.primary.value > 0
                        ):
                            implied_units = math.floor(float(alloc.allocation_usd) / cand.primary.value)
                            if implied_units > active_lim.remaining_capacity:
                                budget_passed = False
                                reasons.append(
                                    f"Implied units ({implied_units}) at ${alloc.allocation_usd} exceeds remaining_capacity ({active_lim.remaining_capacity} units) for {alloc.ad_variant_id} @ {alloc.scope.scope_id}"
                                )

        # 4. Independent Metric Recalculation vs decision_metrics_json
        actual_dm_map = {(dm.ad_variant_id, dm.scope.scope_id): dm for dm in plan.decision_metrics}
        if len(actual_dm_map) != len(plan.decision_metrics):
            metrics_passed = False
            reasons.append("Duplicate (ad_variant_id, scope_id) entries in decision_metrics_json")

        for key, exp_c in expected_map.items():
            act_dm = actual_dm_map.get(key)
            if not act_dm:
                metrics_passed = False
                reasons.append(f"Missing decision_metrics entry for {key[0]} @ {key[1]}")
                continue
            exp_dm = exp_c.to_decision_metric_item()
            if act_dm.spend_usd != exp_dm.spend_usd:
                metrics_passed = False
                reasons.append(f"Spend mismatch for {key[0]}@{key[1]}: {act_dm.spend_usd} vs {exp_dm.spend_usd}")
            if act_dm.qualifying_outcomes != exp_dm.qualifying_outcomes:
                metrics_passed = False
                reasons.append(
                    f"Outcomes mismatch for {key[0]}@{key[1]}: {act_dm.qualifying_outcomes} vs {exp_dm.qualifying_outcomes}"
                )
            if act_dm.primary != exp_dm.primary:
                metrics_passed = False
                reasons.append(f"Primary metric mismatch for {key[0]}@{key[1]}")
            if act_dm.secondary != exp_dm.secondary:
                metrics_passed = False
                reasons.append(f"Secondary metric mismatch for {key[0]}@{key[1]}")

        # 5. Secondary Metric Limit Check on funded placements
        funded_pairs = set(alloc_pairs)
        for item in plan.decision_metrics:
            if (item.ad_variant_id, item.scope.scope_id) in funded_pairs:
                s = item.secondary
                if s.status != "confirmed" or s.meets_limit is not True:
                    secondary_limit_passed = False
                    reasons.append(
                        f"Funded placement {item.ad_variant_id} @ {item.scope.scope_id} does not have confirmed passing secondary limit (status={s.status}, meets_limit={s.meets_limit})"
                    )

        # 6. Genuine Temporal Cutoff & Source Evidence Validation
        cited_source_ids: set[str] = set()
        for ref in plan.evidence_refs:
            src_id = ref.source_id
            cited_source_ids.add(src_id)

            if src_id == req.case_id:
                continue
            elif src_id in self.store.scopes_by_id:
                if src_id not in valid_scope_ids:
                    evidence_passed = False
                    reasons.append(f"Evidence scope {src_id} does not belong to {req.case_id}")
            elif src_id in self.store.ads_by_id:
                ad = self.store.ads_by_id[src_id]
                if ad.campaign_id != req.campaign_id:
                    evidence_passed = False
                    reasons.append(f"Evidence ad {src_id} belongs to {ad.campaign_id}, not {req.campaign_id}")
            elif src_id in self.store.deliveries_by_id:
                d = self.store.deliveries_by_id[src_id]
                if d.scope_id not in valid_scope_ids:
                    evidence_passed = False
                    reasons.append(f"Evidence delivery {src_id} does not belong to {req.case_id}")
                if d.delivery_date > req.as_of:
                    cutoff_passed = False
                    reasons.append(f"Delivery {src_id} date {d.delivery_date} > as_of {req.as_of}")
            elif src_id in self._limits_by_id:
                lim = self._limits_by_id[src_id]
                if lim.scope_id not in valid_scope_ids:
                    evidence_passed = False
                    reasons.append(f"Evidence limit {src_id} does not belong to {req.case_id}")
                if lim.reported_on > req.as_of:
                    cutoff_passed = False
                    reasons.append(f"Limit {src_id} reported_on {lim.reported_on} > as_of {req.as_of}")
                if lim.effective_on > req.decision_deadline:
                    cutoff_passed = False
                    reasons.append(
                        f"Limit {src_id} effective_on {lim.effective_on} > decision_deadline {req.decision_deadline}"
                    )
            elif src_id in self._outcomes_by_id:
                o = self._outcomes_by_id[src_id]
                if o.delivery_id not in valid_delivery_ids:
                    evidence_passed = False
                    reasons.append(f"Outcome report {src_id} does not belong to {req.case_id}")
                if o.reported_on > req.as_of:
                    cutoff_passed = False
                    reasons.append(f"Outcome report {src_id} reported_on {o.reported_on} > as_of {req.as_of}")
                latest, _ = self.store.resolve_outcome_report(o.delivery_id, o.event, req.as_of)
                if latest and latest.report_id != o.report_id:
                    cutoff_passed = False
                    reasons.append(f"Outcome report {src_id} is superseded by {latest.report_id}")
            elif src_id in self._secondary_by_id:
                s = self._secondary_by_id[src_id]
                if s.delivery_id not in valid_delivery_ids:
                    evidence_passed = False
                    reasons.append(f"Secondary report {src_id} does not belong to {req.case_id}")
                if s.reported_on > req.as_of:
                    cutoff_passed = False
                    reasons.append(f"Secondary report {src_id} reported_on {s.reported_on} > as_of {req.as_of}")
                latest_s, _ = self.store.resolve_secondary_report(s.delivery_id, s.metric, req.as_of)
                if latest_s and latest_s.report_id != s.report_id:
                    cutoff_passed = False
                    reasons.append(f"Secondary report {src_id} is superseded by {latest_s.report_id}")
            elif src_id in self._segments_by_id:
                v = self._segments_by_id[src_id]
                if v.delivery_id not in valid_delivery_ids:
                    evidence_passed = False
                    reasons.append(f"Video segment {src_id} does not belong to {req.case_id}")
                if v.reported_on > req.as_of:
                    cutoff_passed = False
                    reasons.append(f"Video segment {src_id} reported_on {v.reported_on} > as_of {req.as_of}")
            elif src_id in self.store.ab_tests_by_comparison_id:
                if src_id not in valid_comparison_ids:
                    evidence_passed = False
                    reasons.append(f"A/B comparison {src_id} does not belong to {req.case_id}")
                for arm in self.store.ab_tests_by_comparison_id[src_id]:
                    if arm.reported_on > req.as_of:
                        cutoff_passed = False
                        reasons.append(f"A/B comparison {src_id} arm {arm.arm_id} reported_on {arm.reported_on} > as_of {req.as_of}")
            else:
                retrieval_passed = False
                evidence_passed = False
                reasons.append(f"Unknown source_id referenced in evidence: {src_id}")

        # Verify each funded allocation has its supporting scope & reports cited
        for alloc in plan.allocations:
            if alloc.scope.scope_id not in cited_source_ids:
                evidence_passed = False
                reasons.append(f"Funded scope {alloc.scope.scope_id} missing from evidence_refs")
            cand = expected_map.get((alloc.ad_variant_id, alloc.scope.scope_id))
            if cand:
                for req_src in cand.source_ids:
                    if req_src not in cited_source_ids:
                        evidence_passed = False
                        reasons.append(f"Supporting source {req_src} for funded {alloc.ad_variant_id}@{alloc.scope.scope_id} missing from evidence_refs")

        # Verify creative recommendations & analyzed comparisons cite valid evidence
        for crec in plan.creative_recommendations:
            if crec.ad_variant_id is not None:
                ad = self.store.ads_by_id.get(crec.ad_variant_id)
                if not ad or ad.campaign_id != req.campaign_id:
                    integrity_passed = False
                    reasons.append(f"Creative rec ad_variant_id {crec.ad_variant_id} invalid for {req.campaign_id}")
            if crec.source_id and crec.source_id not in cited_source_ids:
                evidence_passed = False
                reasons.append(f"Creative rec source_id {crec.source_id} not cited in evidence_refs")

        for comp in plan.comparisons:
            if comp.status == "analyzed":
                if not comp.comparison_id or comp.comparison_id not in valid_comparison_ids:
                    evidence_passed = False
                    reasons.append(f"Analyzed comparison {comp.comparison_id} not valid for {req.case_id}")
                elif comp.comparison_id not in cited_source_ids:
                    evidence_passed = False
                    reasons.append(f"Analyzed comparison {comp.comparison_id} not cited in evidence_refs")

        passed = (
            retrieval_passed
            and cutoff_passed
            and metrics_passed
            and eligibility_passed
            and budget_passed
            and secondary_limit_passed
            and integrity_passed
            and evidence_passed
        )

        return CaseVerdict(
            case_id=req.case_id,
            passed=passed,
            retrieval_passed=retrieval_passed,
            cutoff_passed=cutoff_passed,
            metrics_passed=metrics_passed,
            eligibility_passed=eligibility_passed,
            budget_passed=budget_passed,
            secondary_limit_passed=secondary_limit_passed,
            integrity_passed=integrity_passed,
            evidence_passed=evidence_passed,
            reasons=reasons,
        )

    def evaluate_all(self, requests: list[MarketingRequest], plans: list[CasePlan]) -> list[CaseVerdict]:
        verdicts: list[CaseVerdict] = []
        case_counts = Counter(p.case_id for p in plans)
        plan_map = {p.case_id: p for p in plans}
        for req in requests:
            plan = plan_map.get(req.case_id)
            if not plan:
                verdicts.append(
                    CaseVerdict(
                        case_id=req.case_id,
                        passed=False,
                        retrieval_passed=False,
                        cutoff_passed=False,
                        metrics_passed=False,
                        eligibility_passed=False,
                        budget_passed=False,
                        secondary_limit_passed=False,
                        integrity_passed=False,
                        evidence_passed=False,
                        reasons=[f"Missing plan for case {req.case_id}"],
                    )
                )
            else:
                verdicts.append(
                    self.evaluate_case(req, plan, duplicate_case_id=(case_counts[req.case_id] > 1))
                )
        return verdicts
