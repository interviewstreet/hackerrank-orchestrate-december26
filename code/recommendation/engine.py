from __future__ import annotations

import logging
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from evidence.engine import EvidenceEngine
from evidence.repository import Repository
from metric_registry import load_registry
from phase3c.allocation import ExecutableCandidate, allocate_budget

from .candidates import CandidateFilter
from .calculators import build_default_calculators
from .creative import VideoSegmentDiagnostic
from .executable import build_executable_candidates
from .metrics import MetricExecutor
from .output import build_output_row
from .requests import ParsedRequest, RequestValidationError, parse_request
from llm.context import build_engine_context

logger = logging.getLogger(__name__)


class RecommendationEngine:
    def __init__(self, root: str | Path, *, registry=None, calculators=None,
                 executable_candidate_factory: Callable[[ParsedRequest, Any, list, Any, Any], list[ExecutableCandidate]] | None = None,
                 secondary_evaluator: Callable[[dict[str, Any]], Any] | None = None,
                 secondary_calculators=None):
        self.root = Path(root)
        self.evidence = EvidenceEngine(self.root)
        self.repo: Repository = self.evidence.repo
        self.registry = registry or load_registry(self.root / "code/metric_registry/registries/registry-v1.0.0.json", project_root=self.root)
        self.metrics = MetricExecutor(self.registry, calculators or build_default_calculators(self.registry), secondary_calculators)
        # The production configuration has no factory until a real, reviewed
        # candidate-level contract exists. Tests may inject an isolated fixture
        # factory to prove the ordinary request/evidence/output path end to end.
        self.executable_candidate_factory = executable_candidate_factory or build_executable_candidates
        self.secondary_evaluator = secondary_evaluator
        self.candidate_filter = CandidateFilter(self.repo)
        self.video_diagnostics = VideoSegmentDiagnostic()
        self.candidate_diagnostics: dict[str, dict[str, int]] = {}
        self.last_reasoning_context: dict[str, Any] = {}

    def process(self, row: dict[str, Any]) -> tuple[dict[str, str], Decimal]:
        case_id = str(row.get("case_id") or "unknown")
        budget = self._budget(row.get("budget_usd"))
        try:
            request = parse_request(row)
            package = self.evidence.build_case_evidence(request.case_id)
            for field in ("case_id", "campaign_id", "as_of", "objective", "success_event",
                          "secondary_metric", "secondary_operator", "secondary_limit_pct"):
                if (package.request.get(field) or "") != (row.get(field) or ""):
                    raise ValueError(f"retrieved request {field} does not match input row")
            if self._budget(package.request.get("budget_usd")) != request.budget_usd:
                raise ValueError("retrieved request budget_usd does not match input row")
            candidates, candidate_stats = self.candidate_filter.find(request, package)
            self.candidate_diagnostics[request.case_id] = candidate_stats
            primary_eval = self.metrics.evaluate_primary(package)
            secondary_eval = (self.secondary_evaluator(row) if self.secondary_evaluator is not None
                              else self.metrics.evaluate_secondary(row, package))
            primary = primary_eval.to_output()
            secondary = secondary_eval.to_output() if secondary_eval else None
            creative, comparisons, creative_refs = self.video_diagnostics.evaluate(request, package)
            allocations: list[dict] = []
            # Allocation requires approved, calculable primary and every requested secondary constraint.
            # The current unreleased registry intentionally has no approved calculators, so all current cases
            # remain unallocated rather than inventing performance or ignoring a secondary limit.
            executable_candidates = []
            if primary_eval.calculable and (secondary_eval is None or secondary_eval.calculable):
                if self.executable_candidate_factory is not None:
                    executable_candidates = self.executable_candidate_factory(
                        request, package, candidates, primary_eval, secondary_eval
                    )
                allocations = self._allocate(request, executable_candidates)
            refs = self._references(package, candidates, primary_eval, secondary_eval, creative_refs)
            reason = self._rationale(request, primary_eval, secondary_eval, candidate_stats)
            placements = [(c.ad_id, c.scope["scope_id"]) for c in candidates]
            row_out = build_output_row(request.case_id, budget, primary, secondary, refs, reason,
                                       allocations=allocations, creative=creative, comparisons=comparisons,
                                       placements=placements)
            try:
                self.last_reasoning_context = build_engine_context(
                    package, candidates, candidate_stats, primary_eval, secondary_eval, allocations
                )
            except Exception as context_exc:
                # Optional reasoning context must never alter a deterministic decision.
                logger.warning("case %s reasoning context unavailable: %s", case_id, context_exc)
                self.last_reasoning_context = {"context_error": str(context_exc)}
            return row_out, budget
        except Exception as exc:
            logger.exception("case %s failed", case_id)
            primary = {"name": row.get("objective") or "primary_metric", "value": None, "unit": None,
                       "status": "unavailable"}
            secondary = None
            if row.get("secondary_metric"):
                try:
                    limit = float(row.get("secondary_limit_pct")) if row.get("secondary_limit_pct") not in (None, "") else None
                except (TypeError, ValueError):
                    limit = None
                secondary = {"name": row["secondary_metric"], "value": None, "unit": "percent" if limit is not None else None,
                             "status": "unavailable", "operator": row.get("secondary_operator") or None,
                             "limit": limit, "meets_limit": None}
            rationale = f"No allocation was made because this request could not be processed safely: {type(exc).__name__}: {exc}."
            row_out = build_output_row(case_id, budget, primary, secondary, [
                {"source_id": case_id, "detail": f"Request processing failed: {type(exc).__name__}: {exc}"}
            ], rationale)
            self.last_reasoning_context = {"metric_blockers": {"processing_error": str(exc)}}
            return row_out, budget

    @staticmethod
    def _allocate(request: ParsedRequest, candidates) -> list[dict]:
        # CandidateFilter returns operational pairs only. They become allocatable
        # only when candidate-level metric, lineage, limit, and USD-capacity checks
        # have produced an ExecutableCandidate for the Phase 3C allocator.
        executable = (candidate for candidate in candidates if isinstance(candidate, ExecutableCandidate))
        return list(allocate_budget(request.budget_usd, executable).allocations)

    @staticmethod
    def _references(package, candidates, primary_eval, secondary_eval, extra_refs=()) -> list[dict]:
        refs = [{"source_id": package.request["case_id"], "detail": "Structured request, budget, objective, constraints and as_of cutoff."}]
        refs.extend(extra_refs)
        if package.campaign_brief:
            refs.append({"source_id": package.campaign_brief["filename"], "detail": "Campaign brief retrieved for campaign context."})
        for scope in package.eligible_scopes:
            refs.append({"source_id": scope.source_id, "detail": "Request scope marked eligible; this alone does not select a creative."})
        for candidate in candidates:
            refs.append({"source_id": candidate.ad_id, "detail": "Campaign ad paired with an eligible scope and explicit current capacity; not performance evidence."})
            refs.append({"source_id": candidate.limit["limit_id"], "detail": "Ad/scope limit record reported and effective by as_of."})
        if primary_eval.metric_spec_id:
            refs.append({"source_id": primary_eval.metric_spec_id, "detail": f"Primary metric unavailable: {primary_eval.reason}"})
        cutoff = package.request["as_of"]
        primary_event = package.request.get("success_event")
        primary_refs = [r for r in package.outcomes if r.metric_name == primary_event
                        and r.raw.get("reported_on") and r.raw["reported_on"] <= cutoff]
        for record in sorted(primary_refs, key=lambda r: r.source_id)[:10]:
            state = record.status.value if record.status else "unknown"
            refs.append({"source_id": record.source_id, "detail": f"{primary_event} evidence status={state}; {record.reason or 'retrieved by Phase 2B'}"})
        secondary_metric = package.request.get("secondary_metric")
        secondary_refs = [r for r in package.secondary_reports if r.metric_name == secondary_metric
                          and r.raw.get("reported_on") and r.raw["reported_on"] <= cutoff]
        for record in sorted(secondary_refs, key=lambda r: r.source_id)[:10]:
            state = record.status.value if record.status else "unknown"
            refs.append({"source_id": record.source_id, "detail": f"{secondary_metric} evidence status={state}; {record.reason or 'retrieved by Phase 2B'}"})
        return refs

    @staticmethod
    def _rationale(request: ParsedRequest, primary_eval, secondary_eval, stats: dict) -> str:
        parts = [f"No rollout was funded from the requested USD {request.budget_usd:.2f}."]
        parts.append(f"Primary metric '{request.objective}' is not calculable: {primary_eval.reason}")
        if secondary_eval:
            parts.append(f"Secondary constraint '{request.secondary_metric}' is unverified: {secondary_eval.reason}")
        parts.append(
            "Candidate screen examined {scope_ad_pairs_examined} eligible scope/ad pairs across {eligible_scopes} eligible scopes: "
            "{explicit_capacity_candidates} have positive known USD capacity, {excluded_missing_ad_limit} lack an applicable limit, "
            "{excluded_unknown_capacity} have unknown capacity or spend caps, {excluded_zero_capacity} have zero capacity, "
            "{excluded_undocumented_capacity_unit} have positive capacity with an undocumented or non-USD unit, "
            "and {excluded_ambiguous_limit} have tied current limits. "
            "Performance ranking and secondary-limit compliance remain unavailable, so funds stay unallocated."
            .format(**stats)
        )
        return " ".join(parts)

    @staticmethod
    def _budget(value: Any) -> Decimal:
        try:
            budget = Decimal(str(value))
        except Exception:
            return Decimal("0")
        return budget if budget.is_finite() and budget >= 0 else Decimal("0")
