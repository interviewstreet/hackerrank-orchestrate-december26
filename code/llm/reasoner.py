from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from .prompts import REPAIR_PROMPT, SYSTEM_PROMPT, SYSTEM_PROMPT_VERSION
from .schemas import LLMResponse, SchemaError
from .validation import validate_response


def user_prompt(context: dict[str, Any], repair_errors: list[dict[str, str]] | None = None) -> str:
    payload: dict[str, Any] = {"context": context, "response_schema": _schema_shape()}
    if repair_errors:
        payload["repair_errors"] = repair_errors
        payload["repair_instruction"] = REPAIR_PROMPT
    payload["prompt_version"] = SYSTEM_PROMPT_VERSION
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def parse_and_validate(raw: str, context: dict[str, Any]) -> tuple[LLMResponse | None, list[dict[str, str]], str | None]:
    try:
        response = LLMResponse.parse(raw)
    except SchemaError as exc:
        return None, [{"code": "schema_error", "path": "response", "message": str(exc)}], "schema"
    issues = validate_response(response, context)
    serialized = [{"code": issue.code, "path": issue.path, "message": issue.message} for issue in issues]
    return (response, [], None) if not issues else (None, serialized, "evidence")


def _schema_shape() -> dict[str, Any]:
    return {
        "request_interpretation": {"summary": "string", "objective": "string|null", "constraints": ["string"], "status": "understood|partially_understood|unavailable"},
        "decision_summary": {"status": "allocated|partially_allocated|abstained|unavailable", "summary": "string"},
        "recommendations": [{"text": "string", "recommendation_type": "allocation_explanation|optimization|creative|measurement|hold|other", "supporting_evidence_refs": ["string"], "evidence_strength": "confirmed|partial|pending|unavailable|hypothesis", "limitations": ["string"]}],
        "comparisons": [{"entities": ["string", "string"], "metric": "string", "evidence_refs": ["string"], "basis": "descriptive|experimental", "conclusion": "string", "limitations": ["string"]}],
        "creative_recommendations": [{"candidate_id": "string|null", "element": "string", "suggestion": "string", "evidence_refs": ["string"], "evidence_strength": "confirmed|partial|pending|unavailable|hypothesis", "limitations": ["string"]}],
        "experiment_proposals": [{"status": "proposed", "hypothesis": "string", "variable": "string", "control": "string", "treatment": "string", "target_audience": "string", "primary_success_metric": "string", "required_evidence": ["string"], "measurement_window": "string|null", "feasibility_constraints": ["string"]}],
        "limitations": ["string"], "supporting_evidence_refs": ["string"], "rationale": "string",
    }
