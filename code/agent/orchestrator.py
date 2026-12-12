import json
from typing import Any, Dict, List
from analytics.metrics import compute_scope_ad_metrics
from analytics.budget_optimizer import optimize_budget
from analytics.creative_inspector import inspect_creatives
from analytics.ab_analysis import analyze_comparisons
from agent.reasoning import UsageTracker, build_evidence_refs, build_rationale


class CampaignOrchestrator:
    """End-to-end deterministic evidence-driven orchestrator for a marketing request."""

    def __init__(self, brief_retriever: Any, evidence_retriever: Any, usage_tracker: UsageTracker):
        self.brief_retriever = brief_retriever
        self.retriever = evidence_retriever
        self.usage_tracker = usage_tracker

    def process_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        case_id = request["case_id"]
        campaign_id = request["campaign_id"]
        as_of = request["as_of"]

        brief = self.brief_retriever.get_brief(campaign_id)
        scopes = self.retriever.get_case_scopes(case_id)
        campaign_ads = self.retriever.get_campaign_ads(campaign_id, include_peer=False)
        ads_by_id = {a["ad_id"]: a for a in campaign_ads}

        metrics_list: List[Dict[str, Any]] = []
        for scope in scopes:
            sid = scope["scope_id"]
            deliveries = self.retriever.get_deliveries_for_scope(sid, as_of)
            by_ad: Dict[str, List[Dict[str, Any]]] = {}
            for d in deliveries:
                aid = d["ad_id"]
                if aid in ads_by_id:
                    by_ad.setdefault(aid, []).append(d)
            for aid, ad_deliveries in sorted(by_ad.items()):
                m = compute_scope_ad_metrics(
                    self.retriever, request, scope, ads_by_id[aid], ad_deliveries
                )
                if m is not None:
                    metrics_list.append(m)

        allocations, unallocated_usd, rejection_notes = optimize_budget(
            self.retriever, request, scopes, metrics_list
        )

        creative_recs, creative_refs = inspect_creatives(
            self.retriever, request, metrics_list
        )

        comparisons, comp_refs = analyze_comparisons(
            self.retriever, request, metrics_list, float(unallocated_usd), creative_recs
        )

        evidence_refs = build_evidence_refs(
            self.retriever,
            request,
            scopes,
            metrics_list,
            allocations,
            creative_refs + comp_refs,
        )

        rationale = build_rationale(
            request, allocations, unallocated_usd, metrics_list, rejection_notes, comparisons
        )

        # Strip internal helper fields from decision_metrics_json
        clean_metrics = [
            {
                "ad_variant_id": m["ad_variant_id"],
                "scope": m["scope"],
                "spend_usd": m["spend_usd"],
                "qualifying_outcomes": m["qualifying_outcomes"],
                "primary": m["primary"],
                "secondary": m["secondary"],
            }
            for m in metrics_list
        ]

        self.usage_tracker.record_request(used_llm=False)

        return {
            "case_id": case_id,
            "allocations_json": json.dumps(allocations, separators=(",", ":"), ensure_ascii=False),
            "unallocated_budget_usd": unallocated_usd,
            "decision_metrics_json": json.dumps(clean_metrics, separators=(",", ":"), ensure_ascii=False),
            "creative_recommendations_json": json.dumps(creative_recs, separators=(",", ":"), ensure_ascii=False),
            "comparisons_json": json.dumps(comparisons, separators=(",", ":"), ensure_ascii=False),
            "evidence_refs_json": json.dumps(evidence_refs, separators=(",", ":"), ensure_ascii=False),
            "rationale": rationale,
        }
