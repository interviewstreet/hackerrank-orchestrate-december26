from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from allocator import allocate_budget
from creative_analyzer import build_creative_and_experiment_recs, build_rationale
from data_loader import DatasetStore
from metrics import reconstruct_case_metrics
from models import CasePlan, MarketingRequest


class CampaignAgent:
    def __init__(self, dataset_dir: str | Path = "dataset") -> None:
        self.store = DatasetStore(dataset_dir)

    def process_case(self, req: MarketingRequest) -> CasePlan:
        # 1. Metric reconstruction (Phase 2)
        candidates = reconstruct_case_metrics(self.store, req)

        # 2. Allocation engine (Phase 3)
        alloc_res = allocate_budget(req, candidates)

        # 3. Creative & Experiment reasoning (Phase 4)
        creative_recs, comparisons, evidence_refs = build_creative_and_experiment_recs(
            self.store,
            req,
            candidates,
            alloc_res.allocations,
            alloc_res.unallocated_budget_usd,
        )

        # 4. Rationale synthesis
        rationale = build_rationale(
            req,
            alloc_res.allocations,
            alloc_res.unallocated_budget_usd,
            candidates,
            creative_recs,
            comparisons,
        )

        decision_metrics = [c.to_decision_metric_item() for c in candidates]

        return CasePlan(
            case_id=req.case_id,
            allocations=alloc_res.allocations,
            unallocated_budget_usd=alloc_res.unallocated_budget_usd,
            decision_metrics=decision_metrics,
            creative_recommendations=creative_recs,
            comparisons=comparisons,
            evidence_refs=evidence_refs,
            rationale=rationale,
        )

    def run_all(self, requests: list[MarketingRequest]) -> list[CasePlan]:
        plans = []
        for req in requests:
            plans.append(self.process_case(req))
        return plans
