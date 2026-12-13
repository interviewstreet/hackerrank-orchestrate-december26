from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

from data_loader import DatasetStore, parse_question_ad_contributions
from models import (
    AdCreative,
    AdLimit,
    CaseScope,
    DecisionMetricItem,
    DeliveryRecord,
    MarketingRequest,
    MetricStatus,
    PrimaryMetric,
    ScopeRef,
    SecondaryMetric,
)


@dataclass
class CandidatePerformance:
    case_id: str
    ad_id: str
    scope_id: str
    scope: CaseScope
    ad: AdCreative
    deliveries: list[DeliveryRecord]
    total_spend_usd: float
    total_impressions: int
    total_clicks: int
    total_interactions: int
    total_video_starts: int
    qualifying_outcomes: Optional[int]
    primary: PrimaryMetric
    secondary: SecondaryMetric
    active_limit: Optional[AdLimit]
    excluded_record_ids: list[str] = field(default_factory=list)
    source_ids: list[str] = field(default_factory=list)
    # Net value / projection fields
    is_full_budget_reservation: bool = False
    reservation_price_usd: Optional[float] = None
    projected_outcomes: Optional[int] = None
    unit_contribution_usd: Optional[float] = None
    expected_net_per_dollar: Optional[float] = None

    def to_decision_metric_item(self) -> DecisionMetricItem:
        return DecisionMetricItem(
            ad_variant_id=self.ad_id,
            scope=ScopeRef(scope_id=self.scope_id),
            spend_usd=round(self.total_spend_usd, 2),
            qualifying_outcomes=self.qualifying_outcomes,
            primary=self.primary,
            secondary=self.secondary,
        )


def reconstruct_case_metrics(
    store: DatasetStore, req: MarketingRequest
) -> list[CandidatePerformance]:
    scopes = store.scopes_by_case_id.get(req.case_id, [])
    question_ad_terms = parse_question_ad_contributions(req.question, req.as_of)
    is_reservation_mode = "full-budget alternatives" in req.question.lower()

    results: list[CandidatePerformance] = []

    for sc in scopes:
        deliveries = store.deliveries_by_scope_id.get(sc.scope_id, [])
        by_ad: dict[str, list[DeliveryRecord]] = defaultdict(list)
        for d in deliveries:
            ad = store.ads_by_id.get(d.ad_id)
            if ad and ad.ad_source == "campaign":
                by_ad[d.ad_id].append(d)

        for ad_id, ad_delivs in sorted(by_ad.items()):
            ad = store.ads_by_id[ad_id]
            active_lim, excluded_lims = store.get_active_ad_limit(
                sc.scope_id, ad_id, req.as_of, req.decision_deadline
            )
            excluded_ids = [lim.limit_id for lim in excluded_lims]
            source_ids: list[str] = [sc.scope_id]
            if active_lim:
                source_ids.append(active_lim.limit_id)

            total_spend = sum(d.spend_usd for d in ad_delivs)
            total_imp = sum(d.impressions for d in ad_delivs)
            total_clicks = sum(d.clicks for d in ad_delivs)
            total_inter = sum(d.interactions for d in ad_delivs)
            total_vstarts = sum(d.video_starts or 0 for d in ad_delivs)

            # Resolve outcome reports
            resolved_outcomes = []
            for d in ad_delivs:
                rep, excl = store.resolve_outcome_report(d.delivery_id, req.success_event, req.as_of)
                excluded_ids.extend(e.report_id for e in excl)
                if rep is not None:
                    resolved_outcomes.append(rep)
                    source_ids.append(rep.report_id)

            out_status: MetricStatus
            qual_outcomes: Optional[int] = None
            if len(resolved_outcomes) < len(ad_delivs) or not resolved_outcomes:
                out_status = "unavailable"
            else:
                missing_counts = [r for r in resolved_outcomes if r.count is None]
                if missing_counts:
                    if any(r.settles_on and r.settles_on > req.as_of for r in missing_counts):
                        out_status = "pending"
                    else:
                        out_status = "unavailable"
                else:
                    qual_outcomes = sum(int(r.count) for r in resolved_outcomes if r.count is not None)
                    out_status = "confirmed"

            # Resolve secondary reports
            resolved_secs = []
            for d in ad_delivs:
                rep, excl = store.resolve_secondary_report(d.delivery_id, req.secondary_metric, req.as_of)
                excluded_ids.extend(e.report_id for e in excl)
                if rep is not None:
                    resolved_secs.append(rep)
                    source_ids.append(rep.report_id)

            sec_status: MetricStatus
            sec_val: Optional[float] = None
            sec_num: Optional[int] = None
            sec_den: Optional[int] = None
            meets_limit: Optional[bool] = None

            if len(resolved_secs) < len(ad_delivs) or not resolved_secs:
                sec_status = "unavailable"
            else:
                missing_nums = [r for r in resolved_secs if r.numerator is None]
                if missing_nums:
                    if any(r.settles_on and r.settles_on > req.as_of for r in missing_nums):
                        sec_status = "pending"
                    else:
                        sec_status = "unavailable"
                else:
                    sec_num = sum(int(r.numerator) for r in resolved_secs if r.numerator is not None)
                    sec_den = sum(r.denominator for r in resolved_secs)
                    if sec_den <= 0:
                        sec_status = "unavailable"
                    else:
                        sec_status = "confirmed"
                        sec_val = round((sec_num / sec_den) * 100.0, 2)
                        if req.secondary_operator == "<=":
                            meets_limit = sec_val <= req.secondary_limit_pct
                        else:
                            meets_limit = sec_val >= req.secondary_limit_pct

            secondary = SecondaryMetric(
                name=req.secondary_metric,
                value=sec_val,
                unit="percent",
                status=sec_status,
                operator=req.secondary_operator,
                limit=req.secondary_limit_pct,
                meets_limit=meets_limit,
                numerator=sec_num,
                denominator=sec_den,
            )

            # Primary metric
            is_res = False
            res_price: Optional[float] = None
            proj_outcomes: Optional[int] = None
            unit_contrib: Optional[float] = None
            exp_net_per_dollar: Optional[float] = None

            if req.objective == "cost_per_outcome":
                if out_status != "confirmed" or qual_outcomes is None:
                    primary = PrimaryMetric(
                        name="cost_per_outcome", value=None, unit="USD", status=out_status
                    )
                elif qual_outcomes == 0:
                    primary = PrimaryMetric(
                        name="cost_per_outcome", value=None, unit="USD", status="unavailable"
                    )
                else:
                    cpo = round(total_spend / qual_outcomes, 2)
                    primary = PrimaryMetric(
                        name="cost_per_outcome", value=cpo, unit="USD", status="confirmed"
                    )
            elif req.objective == "max_confirmed_outcomes":
                if out_status != "confirmed" or qual_outcomes is None:
                    primary = PrimaryMetric(
                        name="max_confirmed_outcomes", value=None, unit="count", status=out_status
                    )
                else:
                    primary = PrimaryMetric(
                        name="max_confirmed_outcomes",
                        value=float(qual_outcomes),
                        unit="count",
                        status="confirmed",
                    )
            else:  # net_value
                if is_reservation_mode or (active_lim and active_lim.parsed_contribution_usd is not None):
                    is_res = True
                    res_price = (
                        active_lim.max_spend_usd
                        if active_lim and active_lim.max_spend_usd is not None
                        else (sc.max_spend_usd if sc.max_spend_usd is not None else req.budget_usd)
                    )
                    unit_contrib = (
                        active_lim.parsed_contribution_usd
                        if active_lim and active_lim.parsed_contribution_usd is not None
                        else req.outcome_value_usd
                    )
                    incentive = req.incentive_cost_usd or 0.0
                    if (
                        out_status == "confirmed"
                        and qual_outcomes is not None
                        and total_spend > 0
                        and unit_contrib is not None
                        and res_price is not None
                    ):
                        proj_outcomes = math.floor(res_price * (qual_outcomes / total_spend))
                        net_val = round(proj_outcomes * (unit_contrib - incentive) - res_price, 2)
                        exp_net_per_dollar = net_val / res_price if res_price > 0 else 0.0
                        primary = PrimaryMetric(
                            name="net_value", value=net_val, unit="USD", status="projected"
                        )
                    else:
                        primary = PrimaryMetric(
                            name="net_value", value=None, unit="USD", status=out_status
                        )
                else:
                    if req.outcome_value_usd is not None:
                        unit_contrib = req.outcome_value_usd
                    elif ad_id in question_ad_terms:
                        unit_contrib = question_ad_terms[ad_id]
                    incentive = req.incentive_cost_usd or 0.0
                    if (
                        out_status == "confirmed"
                        and qual_outcomes is not None
                        and unit_contrib is not None
                    ):
                        net_val = round(
                            qual_outcomes * (unit_contrib - incentive) - total_spend, 2
                        )
                        if total_spend > 0:
                            exp_net_per_dollar = (
                                (qual_outcomes / total_spend) * (unit_contrib - incentive) - 1.0
                            )
                        primary = PrimaryMetric(
                            name="net_value", value=net_val, unit="USD", status="confirmed"
                        )
                    else:
                        primary = PrimaryMetric(
                            name="net_value", value=None, unit="USD", status=out_status
                        )

            results.append(
                CandidatePerformance(
                    case_id=req.case_id,
                    ad_id=ad_id,
                    scope_id=sc.scope_id,
                    scope=sc,
                    ad=ad,
                    deliveries=ad_delivs,
                    total_spend_usd=total_spend,
                    total_impressions=total_imp,
                    total_clicks=total_clicks,
                    total_interactions=total_inter,
                    total_video_starts=total_vstarts,
                    qualifying_outcomes=qual_outcomes,
                    primary=primary,
                    secondary=secondary,
                    active_limit=active_lim,
                    excluded_record_ids=excluded_ids,
                    source_ids=list(dict.fromkeys(source_ids)),
                    is_full_budget_reservation=is_res,
                    reservation_price_usd=res_price,
                    projected_outcomes=proj_outcomes,
                    unit_contribution_usd=unit_contrib,
                    expected_net_per_dollar=exp_net_per_dollar,
                )
            )

    return results
