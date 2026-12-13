import csv
import json
from pathlib import Path

import pytest

from llm.context import MAX_CONTEXT_CHARS, build_reasoning_context
from llm.pipeline import LLMReasoningPipeline, enrich_output_row
from llm.provider import (DisabledProvider, MockProvider, OpenAICompatibleProvider,
                          ProviderRateLimit, ProviderTimeout, provider_from_env)
from llm.schemas import LLMResponse, SchemaError
from llm.validation import validate_response
from recommendation.engine import RecommendationEngine
from recommendation.output import OUTPUT_COLUMNS


ROOT = Path(__file__).resolve().parents[2]


def context(*, status="unavailable", allocations=None, refs=None, candidate_ids=("ad_1",)):
    return {
        "request": {"request_id": "case_1", "request_text": "Improve qualified campaign outcomes.",
                    "campaign_id": "campaign_01", "objective": "cost_per_outcome", "success_event": "qualified_lead",
                    "budget_usd": "20", "as_of": "2026-12-01", "secondary_metric": None,
                    "secondary_operator": None, "secondary_limit": None},
        "campaign_brief": "Audience and objective from the campaign brief.",
        "eligible_candidates": [{"candidate_id": ad} for ad in candidate_ids],
        "candidate_exclusions": {"excluded_unknown_capacity": 1},
        "deterministic_metrics": [{"ad_variant_id": ad, "primary": {"name": "cost_per_outcome", "value": None,
             "unit": "USD/outcome", "status": status}, "secondary": None} for ad in candidate_ids],
        "metric_blockers": {"primary": {"name": "cost_per_outcome", "status": status, "reason": "No approved result."}},
        "allocations": allocations or [], "unallocated_budget_usd": "20.00",
        "creative_metadata": [], "existing_comparisons": [],
        "evidence_references": refs or [
            {"source_id": "case_1", "detail": "Request details", "request_id": "case_1", "status": "context_only"},
            {"source_id": "report_1", "detail": "Outcome report", "request_id": "case_1", "status": "confirmed"},
        ],
        "completed_comparison_ids": [],
    }


def response(**updates):
    value = {
        "request_interpretation": {"summary": "The request seeks qualified outcomes within its stated constraints.",
                                   "objective": "cost_per_outcome", "constraints": ["Use evidence available by the cutoff."],
                                   "status": "understood"},
        "decision_summary": {"status": "abstained", "summary": "Keep the deterministic abstention in place."},
        "recommendations": [{"text": "Gather finalized, linked outcome evidence before ranking candidates.",
            "recommendation_type": "measurement", "supporting_evidence_refs": [],
            "evidence_strength": "unavailable", "limitations": ["No confirmed primary metric is available."]}],
        "comparisons": [], "creative_recommendations": [], "experiment_proposals": [],
        "limitations": ["Current evidence does not support a performance ranking."],
        "supporting_evidence_refs": [],
        "rationale": "No performance claim is made while the primary result remains unavailable.",
    }
    value.update(updates)
    return json.dumps(value)


def test_valid_structured_response_and_mock_provider():
    ctx = context()
    outcome = LLMReasoningPipeline(MockProvider([response()])).reason(ctx)
    assert outcome.response is not None
    assert outcome.attempts == 1
    assert not outcome.fallback


@pytest.mark.parametrize("raw", ["not json", json.dumps({"rationale": "missing required fields"})])
def test_invalid_json_and_missing_fields_are_schema_failures(raw):
    outcome = LLMReasoningPipeline(MockProvider([raw, raw])).reason(context())
    assert outcome.response is None and outcome.fallback
    assert outcome.schema_failures == 2
    assert outcome.errors[-1]["code"] == "schema_error"


def test_unknown_evidence_reference_is_repaired_once():
    invalid = json.loads(response())
    invalid["supporting_evidence_refs"] = ["report_from_another_case"]
    outcome = LLMReasoningPipeline(MockProvider([json.dumps(invalid), response()])).reason(context())
    assert outcome.response is not None
    assert outcome.evidence_validation_failures == 1
    assert outcome.attempts == 2


def test_cross_request_reference_is_rejected():
    ctx = context(refs=[{"source_id": "foreign_report", "request_id": "case_other", "status": "confirmed", "detail": "foreign"}])
    parsed = LLMResponse.parse(response(supporting_evidence_refs=["foreign_report"]))
    issues = validate_response(parsed, ctx)
    assert any(issue.code == "cross_request_evidence_reference" for issue in issues)


def test_fabricated_reference_in_rationale_is_rejected():
    parsed = LLMResponse.parse(response(rationale="Review report_999 before deciding."))
    assert "fabricated_evidence_reference" in {issue.code for issue in validate_response(parsed, context())}


def test_unavailable_metric_cannot_be_claimed_confirmed():
    value = json.loads(response())
    value["recommendations"][0].update({"text": "The cost_per_outcome was confirmed.",
        "supporting_evidence_refs": ["report_1"], "evidence_strength": "confirmed"})
    issues = validate_response(LLMResponse.parse(json.dumps(value)), context())
    assert {issue.code for issue in issues} >= {"unsupported_confirmed_metric"}


def test_missing_metric_cannot_be_called_zero():
    parsed = LLMResponse.parse(response(rationale="The unavailable cost_per_outcome is zero."))
    assert "missing_value_treated_as_zero" in {issue.code for issue in validate_response(parsed, context())}


def test_descriptive_comparison_cannot_claim_causality():
    value = json.loads(response())
    value["comparisons"] = [{"entities": ["ad_1", "ad_2"], "metric": "cost_per_outcome",
        "evidence_refs": ["report_1"], "basis": "descriptive", "conclusion": "ad_1 caused the change.", "limitations": []}]
    issues = validate_response(LLMResponse.parse(json.dumps(value)), context())
    assert "causal_claim_from_descriptive_comparison" in {issue.code for issue in issues}


def test_llm_cannot_change_allocation_amount_or_status():
    parsed = LLMResponse.parse(response(
        decision_summary={"status": "allocated", "summary": "Allocated USD 15."},
        rationale="The allocation funds the campaign with USD 15."))
    codes = {issue.code for issue in validate_response(parsed, context())}
    assert "allocation_status_changed" in codes
    assert "unsupported_numeric_claim" in codes


def test_llm_cannot_direct_allocation_changes_without_numbers():
    value = json.loads(response())
    value["recommendations"][0]["text"] = "Move budget from the deterministic allocation to ad_1."
    issues = validate_response(LLMResponse.parse(json.dumps(value)), context())
    assert "allocation_override_attempt" in {issue.code for issue in issues}


def test_ineligible_candidate_recommendation_is_rejected():
    value = json.loads(response())
    value["creative_recommendations"] = [{"candidate_id": "ad_999", "element": "headline",
        "suggestion": "Try a clearer headline as a hypothesis.", "evidence_refs": [],
        "evidence_strength": "hypothesis", "limitations": ["This is not a performance finding."]}]
    issues = validate_response(LLMResponse.parse(json.dumps(value)), context())
    assert "ineligible_candidate" in {issue.code for issue in issues}


def test_operational_candidates_cannot_be_called_executable_without_deterministic_allocation():
    parsed = LLMResponse.parse(response(rationale="ad_1 is executable and ready to fund."))
    issues = validate_response(parsed, context())
    assert "unsupported_candidate_eligibility_claim" in {issue.code for issue in issues}


def test_experiment_is_required_to_be_a_proposal():
    value = json.loads(response())
    value["experiment_proposals"] = [{"status": "completed", "hypothesis": "Try a new headline.",
        "variable": "headline", "control": "current", "treatment": "revised", "target_audience": "eligible audience",
        "primary_success_metric": "cost_per_outcome", "required_evidence": ["finalized reports"],
        "measurement_window": None, "feasibility_constraints": []}]
    with pytest.raises(SchemaError, match="must be 'proposed'"):
        LLMResponse.parse(json.dumps(value))


def test_valid_experiment_stays_explicitly_proposed():
    value = json.loads(response())
    value["experiment_proposals"] = [{"status": "proposed", "hypothesis": "A clearer opening may improve engagement.",
        "variable": "opening copy", "control": "current opening", "treatment": "revised opening",
        "target_audience": "the eligible request audience", "primary_success_metric": "cost_per_outcome",
        "required_evidence": ["settled outcome reports linked to randomized assignments"],
        "measurement_window": "until reporting and settlement are complete", "feasibility_constraints": ["Requires approved capacity."]}]
    outcome = LLMReasoningPipeline(MockProvider([json.dumps(value)])).reason(context())
    assert outcome.response is not None
    assert outcome.response.experiment_proposals[0]["status"] == "proposed"


def test_context_is_bounded_and_deterministically_truncated():
    base = context()
    row = {"evidence_refs_json": json.dumps(base["evidence_references"]),
           "decision_metrics_json": json.dumps(base["deterministic_metrics"]),
           "allocations_json": "[]", "creative_recommendations_json": json.dumps([{"text": "x" * 1000}] * 50),
           "comparisons_json": json.dumps([{"text": "y" * 1000}] * 50), "unallocated_budget_usd": "20.00"}
    first = build_reasoning_context(base["request"], row, {"eligible_candidates": [], "candidate_exclusions": {}})
    second = build_reasoning_context(base["request"], row, {"eligible_candidates": [], "candidate_exclusions": {}})
    assert len(json.dumps(first, ensure_ascii=False, sort_keys=True)) <= MAX_CONTEXT_CHARS
    assert first == second
    assert first.get("truncated_item_counts", {}).get("creative_metadata", 0) > 0


@pytest.mark.parametrize("exc", [ProviderTimeout("timeout"), ProviderRateLimit("rate limit"), TimeoutError("raw timeout")])
def test_provider_timeout_and_rate_limit_fallback(exc):
    outcome = LLMReasoningPipeline(MockProvider([exc])).reason(context())
    assert outcome.fallback and outcome.provider_errors == 1
    assert outcome.response is None


def test_repair_prompt_includes_validation_errors():
    invalid = json.loads(response())
    invalid["supporting_evidence_refs"] = ["unknown"]
    provider = MockProvider([json.dumps(invalid), response()])
    outcome = LLMReasoningPipeline(provider).reason(context())
    assert outcome.response is not None
    repair_prompt = provider.calls[1][1]
    assert "repair_errors" in repair_prompt and "unknown_evidence_reference" in repair_prompt


def test_fallback_engine_error_context_does_not_break_reasoning_validation():
    ctx = context()
    ctx["metric_blockers"] = {"processing_error": "request parsing failed"}
    outcome = LLMReasoningPipeline(MockProvider([response()])).reason(ctx)
    assert outcome.response is not None


def test_deterministic_fallback_when_both_responses_fail():
    outcome = LLMReasoningPipeline(MockProvider(["bad", "still bad"])).reason(context())
    assert outcome.fallback and outcome.response is None and outcome.attempts == 2


def test_provider_disabled_without_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert isinstance(provider_from_env(), DisabledProvider)
    outcome = LLMReasoningPipeline(DisabledProvider("missing key")).reason(context())
    assert outcome.fallback and outcome.attempts == 0


def test_openai_compatible_provider_retries_rate_limit_and_uses_configured_model(monkeypatch):
    import io
    import urllib.error
    import llm.provider as provider_module
    calls = []

    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def read(self): return b'{"choices":[{"message":{"content":"{}"}}]}'

    def fake_urlopen(request, timeout):
        calls.append((request, timeout))
        if len(calls) == 1:
            raise urllib.error.HTTPError("https://provider.test", 429, "rate", {}, io.BytesIO(b""))
        return FakeResponse()

    monkeypatch.setattr(provider_module, "urlopen", fake_urlopen)
    monkeypatch.setattr(provider_module.time, "sleep", lambda _seconds: None)
    provider = OpenAICompatibleProvider("test-secret", "configured-model", endpoint="https://provider.test", timeout=4, retries=1)
    assert provider.generate("system", "user") == "{}"
    assert provider.model == "configured-model" and len(calls) == 2
    assert calls[0][1] == 4
    assert calls[0][0].get_header("Authorization") == "Bearer test-secret"


def test_openai_compatible_provider_retries_timeout(monkeypatch):
    import llm.provider as provider_module
    calls = []
    def timeout(_request, timeout):
        calls.append(timeout)
        raise TimeoutError("test")
    monkeypatch.setattr(provider_module, "urlopen", timeout)
    monkeypatch.setattr(provider_module.time, "sleep", lambda _seconds: None)
    provider = OpenAICompatibleProvider("test-secret", "test", endpoint="https://provider.test", retries=1)
    with pytest.raises(ProviderTimeout):
        provider.generate("system", "user")
    assert len(calls) == 2


def test_schema_rejects_unknown_fields():
    value = json.loads(response())
    value["untrusted_extra"] = True
    with pytest.raises(SchemaError, match="unknown"):
        LLMResponse.parse(json.dumps(value))


def test_schema_rejects_malformed_enum_and_duplicate_json_keys():
    value = json.loads(response())
    value["decision_summary"]["status"] = []
    with pytest.raises(SchemaError, match="decision_summary.status"):
        LLMResponse.parse(json.dumps(value))
    with pytest.raises(SchemaError, match="duplicate JSON key"):
        LLMResponse.parse('{"rationale":"first","rationale":"second"}')


def test_real_sample_request_context_uses_deterministic_abstention():
    with (ROOT / "dataset/sample_marketing_requests.csv").open(encoding="utf-8-sig", newline="") as stream:
        request = next(csv.DictReader(stream))
    engine = RecommendationEngine(ROOT)
    row, _ = engine.process(request)
    assert json.loads(row["allocations_json"]) == []
    decisions = json.loads(row["decision_metrics_json"])
    assert all(item["primary"]["status"] != "confirmed" for item in decisions)
    ctx = build_reasoning_context(request, row, engine.last_reasoning_context)
    outcome = LLMReasoningPipeline(MockProvider([response()])).reason(ctx)
    assert outcome.response is not None
    enriched = enrich_output_row(row, outcome.response)
    assert list(enriched) == OUTPUT_COLUMNS
    assert enriched["allocations_json"] == row["allocations_json"]
    assert enriched["decision_metrics_json"] == row["decision_metrics_json"]


def test_cli_run_optional_llm_preserves_deterministic_columns_and_records_fallback(tmp_path, monkeypatch):
    with (ROOT / "dataset/sample_marketing_requests.csv").open(encoding="utf-8-sig", newline="") as stream:
        request = next(csv.DictReader(stream))
    import recommendation.run as runner
    monkeypatch.setattr(runner, "read_requests", lambda _path: [request])
    deterministic_path = tmp_path / "deterministic.csv"
    deterministic_summary = runner.run(ROOT, "sample", deterministic_path)
    llm_path = tmp_path / "reasoned.csv"
    llm_summary = runner.run(ROOT, "sample", llm_path, llm_enabled=True,
                             llm_provider=MockProvider([response()]))
    assert "llm" not in deterministic_summary
    assert llm_summary["llm"]["requests_processed"] == 1
    assert llm_summary["llm"]["successful_responses"] == 1
    with deterministic_path.open(encoding="utf-8", newline="") as stream:
        plain = next(csv.DictReader(stream))
    with llm_path.open(encoding="utf-8", newline="") as stream:
        reasoned = next(csv.DictReader(stream))
    assert set(plain) == set(OUTPUT_COLUMNS) and list(plain) == OUTPUT_COLUMNS
    assert list(reasoned) == OUTPUT_COLUMNS
    for key in ("case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json", "evidence_refs_json"):
        assert reasoned[key] == plain[key]

    fallback = runner.run(ROOT, "sample", tmp_path / "fallback.csv", llm_enabled=True,
                          llm_provider=MockProvider([ProviderTimeout("test timeout")]))
    assert fallback["llm"]["fallback_responses"] == 1
    assert fallback["llm"]["provider_errors"] == 1
    assert fallback["llm"]["request_failures"][0]["case_id"] == request["case_id"]
