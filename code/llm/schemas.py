from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


class SchemaError(ValueError):
    pass


@dataclass(frozen=True)
class LLMResponse:
    request_interpretation: dict[str, Any]
    decision_summary: dict[str, Any]
    recommendations: list[dict[str, Any]]
    comparisons: list[dict[str, Any]]
    creative_recommendations: list[dict[str, Any]]
    experiment_proposals: list[dict[str, Any]]
    limitations: list[str]
    supporting_evidence_refs: list[str]
    rationale: str

    @classmethod
    def parse(cls, raw: str) -> "LLMResponse":
        try:
            value = json.loads(raw, object_pairs_hook=_no_duplicate_object,
                               parse_constant=lambda item: (_ for _ in ()).throw(ValueError(item)))
        except (json.JSONDecodeError, ValueError, TypeError) as exc:
            raise SchemaError(f"response is not valid JSON: {exc}") from exc
        root_fields = {
            "request_interpretation", "decision_summary", "recommendations", "comparisons",
            "creative_recommendations", "experiment_proposals", "limitations",
            "supporting_evidence_refs", "rationale",
        }
        _object(value, root_fields, "response")
        interpretation_fields = {"summary", "objective", "constraints", "status"}
        _object(value["request_interpretation"], interpretation_fields, "request_interpretation")
        _text(value["request_interpretation"]["summary"], "request_interpretation.summary")
        _nullable_text(value["request_interpretation"]["objective"], "request_interpretation.objective")
        _strings(value["request_interpretation"]["constraints"], "request_interpretation.constraints")
        _enum(value["request_interpretation"]["status"], {"understood", "partially_understood", "unavailable"}, "request_interpretation.status")
        _object(value["decision_summary"], {"status", "summary"}, "decision_summary")
        _enum(value["decision_summary"]["status"], {"allocated", "partially_allocated", "abstained", "unavailable"}, "decision_summary.status")
        _text(value["decision_summary"]["summary"], "decision_summary.summary")
        _list_of_objects(value["recommendations"], "recommendations", {
            "text", "recommendation_type", "supporting_evidence_refs", "evidence_strength", "limitations",
        })
        for i, item in enumerate(value["recommendations"]):
            _text(item["text"], f"recommendations[{i}].text")
            _enum(item["recommendation_type"], {"allocation_explanation", "optimization", "creative", "measurement", "hold", "other"}, f"recommendations[{i}].recommendation_type")
            _strings(item["supporting_evidence_refs"], f"recommendations[{i}].supporting_evidence_refs")
            _enum(item["evidence_strength"], {"confirmed", "partial", "pending", "unavailable", "hypothesis"}, f"recommendations[{i}].evidence_strength")
            _strings(item["limitations"], f"recommendations[{i}].limitations")
        _list_of_objects(value["comparisons"], "comparisons", {
            "entities", "metric", "evidence_refs", "basis", "conclusion", "limitations",
        })
        for i, item in enumerate(value["comparisons"]):
            _strings(item["entities"], f"comparisons[{i}].entities", minimum=2)
            _text(item["metric"], f"comparisons[{i}].metric")
            _strings(item["evidence_refs"], f"comparisons[{i}].evidence_refs")
            _enum(item["basis"], {"descriptive", "experimental"}, f"comparisons[{i}].basis")
            _text(item["conclusion"], f"comparisons[{i}].conclusion")
            _strings(item["limitations"], f"comparisons[{i}].limitations")
        _list_of_objects(value["creative_recommendations"], "creative_recommendations", {
            "candidate_id", "element", "suggestion", "evidence_refs", "evidence_strength", "limitations",
        })
        for i, item in enumerate(value["creative_recommendations"]):
            _nullable_text(item["candidate_id"], f"creative_recommendations[{i}].candidate_id")
            _text(item["element"], f"creative_recommendations[{i}].element")
            _text(item["suggestion"], f"creative_recommendations[{i}].suggestion")
            _strings(item["evidence_refs"], f"creative_recommendations[{i}].evidence_refs")
            _enum(item["evidence_strength"], {"confirmed", "partial", "pending", "unavailable", "hypothesis"}, f"creative_recommendations[{i}].evidence_strength")
            _strings(item["limitations"], f"creative_recommendations[{i}].limitations")
        _list_of_objects(value["experiment_proposals"], "experiment_proposals", {
            "status", "hypothesis", "variable", "control", "treatment", "target_audience",
            "primary_success_metric", "required_evidence", "measurement_window", "feasibility_constraints",
        })
        for i, item in enumerate(value["experiment_proposals"]):
            if item["status"] != "proposed":
                raise SchemaError(f"experiment_proposals[{i}].status must be 'proposed'")
            for key in ("hypothesis", "variable", "control", "treatment", "target_audience", "primary_success_metric"):
                _text(item[key], f"experiment_proposals[{i}].{key}")
            _strings(item["required_evidence"], f"experiment_proposals[{i}].required_evidence")
            _nullable_text(item["measurement_window"], f"experiment_proposals[{i}].measurement_window")
            _strings(item["feasibility_constraints"], f"experiment_proposals[{i}].feasibility_constraints")
        _strings(value["limitations"], "limitations")
        _strings(value["supporting_evidence_refs"], "supporting_evidence_refs")
        _text(value["rationale"], "rationale")
        return cls(**value)


def _object(value: Any, fields: set[str], path: str) -> None:
    if not isinstance(value, dict):
        raise SchemaError(f"{path} must be an object")
    missing, unknown = fields - value.keys(), value.keys() - fields
    if missing or unknown:
        raise SchemaError(f"{path} fields invalid; missing={sorted(missing)}, unknown={sorted(unknown)}")


def _list_of_objects(value: Any, path: str, fields: set[str]) -> None:
    if not isinstance(value, list):
        raise SchemaError(f"{path} must be an array")
    for i, item in enumerate(value):
        _object(item, fields, f"{path}[{i}]")


def _text(value: Any, path: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise SchemaError(f"{path} must be a non-empty string")


def _nullable_text(value: Any, path: str) -> None:
    if value is not None:
        _text(value, path)


def _strings(value: Any, path: str, *, minimum: int = 0) -> None:
    if not isinstance(value, list) or len(value) < minimum or any(not isinstance(x, str) or not x.strip() for x in value):
        raise SchemaError(f"{path} must be an array of non-empty strings (minimum {minimum})")


def _enum(value: Any, allowed: set[str], path: str) -> None:
    if not isinstance(value, str) or value not in allowed:
        raise SchemaError(f"{path} must be one of {sorted(allowed)}")


def _no_duplicate_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result
