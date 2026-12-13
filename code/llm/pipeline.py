from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .provider import LLMProvider
from .reasoner import parse_and_validate, user_prompt
from .prompts import SYSTEM_PROMPT
from .schemas import LLMResponse


@dataclass(frozen=True)
class PipelineOutcome:
    response: LLMResponse | None
    errors: tuple[dict[str, str], ...]
    attempts: int
    schema_failures: int
    evidence_validation_failures: int
    provider_errors: int
    fallback: bool
    fallback_reason: str | None = None


class LLMReasoningPipeline:
    def __init__(self, provider: LLMProvider):
        self.provider = provider

    def reason(self, context: dict[str, Any]) -> PipelineOutcome:
        if not self.provider.available:
            return PipelineOutcome(None, (), 0, 0, 0, 0, True,
                                   getattr(self.provider, "reason", "provider unavailable"))
        schema_failures = evidence_failures = provider_errors = attempts = 0
        errors: list[dict[str, str]] = []
        last_repair: list[dict[str, str]] | None = None
        for attempt in range(2):
            attempts += 1
            try:
                raw = self.provider.generate(SYSTEM_PROMPT, user_prompt(context, last_repair))
            except Exception as exc:
                provider_errors += 1
                errors.append({"code": "provider_error", "path": "provider",
                               "message": f"{type(exc).__name__}: {exc}"})
                break
            response, found_errors, failure_kind = parse_and_validate(raw, context)
            if response is not None:
                return PipelineOutcome(response, tuple(errors), attempts, schema_failures,
                                       evidence_failures, provider_errors, False)
            if failure_kind == "schema":
                schema_failures += 1
            else:
                evidence_failures += 1
            errors.extend(found_errors)
            last_repair = found_errors
        reason = "; ".join(item["message"] for item in errors) or "provider unavailable"
        return PipelineOutcome(None, tuple(errors), attempts, schema_failures,
                               evidence_failures, provider_errors, True, reason)


def enrich_output_row(row: dict[str, str], response: LLMResponse) -> dict[str, str]:
    """Add validated prose only; numerical and evidence output stays deterministic."""
    enriched = dict(row)
    creative = json.loads(row["creative_recommendations_json"])
    comparisons = json.loads(row["comparisons_json"])
    for item in response.creative_recommendations:
        creative.append({
            "ad_variant_id": item["candidate_id"],
            "element": item["element"],
            "proposed_change": item["suggestion"],
            "reference": item["evidence_refs"][0] if item["evidence_refs"] else None,
            "evidence_refs": item["evidence_refs"],
            "evidence_strength": item["evidence_strength"],
            "limitations": item["limitations"],
        })
    for item in response.comparisons:
        comparisons.append({
            "status": item["basis"],
            "compared_entities": item["entities"],
            "metric": item["metric"],
            "evidence_refs": item["evidence_refs"],
            "conclusion": item["conclusion"],
            "limitations": item["limitations"],
        })
    for item in response.experiment_proposals:
        comparisons.append({"status": "proposed", **item})
    narrative = [response.decision_summary["summary"], response.rationale]
    narrative.extend(item["text"] for item in response.recommendations)
    narrative.extend(f"Limitation: {item}" for item in response.limitations)
    enriched["creative_recommendations_json"] = json.dumps(creative, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    enriched["comparisons_json"] = json.dumps(comparisons, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    original = row["rationale"].strip()
    enriched["rationale"] = (original + " Reasoning layer: " + " ".join(narrative)).strip()
    # An explicit invariant against future integration changes.
    for column in ("case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json", "evidence_refs_json"):
        if enriched[column] != row[column]:
            raise AssertionError(f"reasoning layer modified deterministic output column {column}")
    return enriched
