from __future__ import annotations

import csv
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from evidence.engine import EvidenceEngine
from evidence.models import EvidenceRecord
from metric_registry import load_registry
from recommendation.candidates import CandidateFilter
from recommendation.engine import RecommendationEngine
from recommendation.metrics import MetricExecutor, evidence_blocker
from recommendation.output import OUTPUT_COLUMNS, OutputValidationError, build_output_row, validate_output_rows
from recommendation.requests import RequestValidationError, parse_request
from phase3c.allocation import ExecutableCandidate


def request_row(**updates):
    row = {"case_id": "case_01", "campaign_id": "campaign_03", "question": "", "as_of": "2026-06-05",
           "budget_usd": "180.00", "objective": "cost_per_outcome", "success_event": "first_fulfilled_attributed_app_order",
           "secondary_metric": "seven_day_uninstall_rate", "secondary_operator": "<=", "secondary_limit_pct": "10"}
    row.update(updates)
    return row


def test_request_parser_valid_and_preserves_additional_source_text():
    row = request_row(question="Use ad_12 in Boston at the cutoff")
    parsed = parse_request(row)
    assert parsed.budget_usd == Decimal("180.00")
    assert parsed.as_of == date(2026, 6, 5)
    assert parsed.mentioned_ad_ids == ("ad_12",)
    assert parsed.raw == row


@pytest.mark.parametrize("updates", [
    {"case_id": ""}, {"campaign_id": ""}, {"budget_usd": "not-money"},
    {"budget_usd": "-1"}, {"as_of": "bad"}, {"objective": ""},
    {"secondary_operator": "~="}, {"secondary_limit_pct": ""},
])
def test_request_parser_rejects_invalid_required_or_constraint_fields(updates):
    with pytest.raises(RequestValidationError):
        parse_request(request_row(**updates))


def test_request_parser_allows_absent_optional_secondary_but_keeps_null_parameters():
    row = request_row(secondary_metric="", secondary_operator="", secondary_limit_pct="", outcome_value_usd="")
    parsed = parse_request(row)
    assert parsed.secondary_metric is None
    assert parsed.raw["outcome_value_usd"] == ""


def test_current_registry_metric_is_blocked_even_when_evidence_is_retrieved():
    registry = load_registry(ROOT / "code/metric_registry/registries/registry-v1.0.0.json", project_root=ROOT)
    package = EvidenceEngine(ROOT).build_case_evidence("case_05")
    result = MetricExecutor(registry).evaluate_primary(package)
    assert not result.calculable
    assert result.status == "unavailable"
    assert "requires_source_linkage" in result.reason
    called = []
    approved_calculator_that_must_not_run = lambda *_: called.append(True)
    executor = MetricExecutor(registry, {next(s.metric_spec_id for s in registry.specifications if s.campaign_id == "campaign_05"):
                                        approved_calculator_that_must_not_run})
    another_package = EvidenceEngine(ROOT).build_case_evidence("case_06")
    assert not executor.evaluate_primary(another_package).calculable
    assert called == []


def test_request_objective_variant_is_not_mislabeled_as_identity_mismatch():
    registry = load_registry(ROOT / "code/metric_registry/registries/registry-v1.0.0.json", project_root=ROOT)
    package = EvidenceEngine(ROOT).build_case_evidence("case_36")
    result = MetricExecutor(registry).evaluate_primary(package)
    assert not result.calculable
    assert result.metric_spec_id
    assert "request-level metric variant" in result.reason
    assert "identity does not match" not in result.reason
    assert set(result.to_output()) == {"name", "value", "unit", "status"}


def test_secondary_formula_known_at_request_level_stays_blocked_without_row_binding():
    registry = load_registry(ROOT / "code/metric_registry/registries/registry-v1.0.0.json", project_root=ROOT)
    executor = MetricExecutor(registry)
    explicit = executor.evaluate_secondary({"secondary_metric": "approved_poster_share_of_qr_entries",
                                            "secondary_operator": ">=", "secondary_limit_pct": "85"})
    unresolved = executor.evaluate_secondary({"secondary_metric": "seven_day_uninstall_rate",
                                              "secondary_operator": "<=", "secondary_limit_pct": "10"})
    assert explicit and not explicit.calculable and "request provides numerator/denominator" in explicit.reason
    assert explicit.to_output() == {"name": "approved_poster_share_of_qr_entries", "value": None,
                                    "unit": "percent", "status": "unavailable", "operator": ">=",
                                    "limit": 85.0, "meets_limit": None}
    assert unresolved and not unresolved.calculable
    assert "No source-backed numerator/denominator" in unresolved.reason


def _synthetic_evidence(report_updates=None, *, eligible=True, duplicate_delivery=False, duplicate_report=False):
    report_updates = report_updates or {}
    scope = EvidenceRecord("case_scopes.sqlite", "case_scopes", "scope1", {"eligible": int(eligible)})
    delivery = EvidenceRecord("delivery_report.sqlite", "delivery_report", "delivery1",
                              {"delivery_date": "2026-11-01", "spend_usd": 25},
                              case_id="case_e", scope_id="scope1", delivery_id="delivery1", ad_id="ad_e")
    base = {"delivery_id": "delivery1", "event": "confirmed_eligible_gift_claim", "stage": "outcome",
            "reported_on": "2026-11-15", "settles_on": "2026-11-20", "count": 3,
            "measurement_definition": "Signed final eligible gift claims"}
    base.update(report_updates)
    report = EvidenceRecord("outcome_reports.sqlite", "outcome_reports", "report1", base,
                            case_id="case_e", scope_id="scope1", delivery_id="delivery1", ad_id="ad_e",
                            metric_name="confirmed_eligible_gift_claim", status=report_updates.get("_status"))
    report.raw.pop("_status", None)
    if report.status is None:
        from evidence.models import EvidenceStatus
        report.status = EvidenceStatus.CONFIRMED
    reports = [report]
    if duplicate_report:
        reports.append(EvidenceRecord("outcome_reports.sqlite", "outcome_reports", "report2", dict(base),
                                      case_id="case_e", scope_id="scope1", delivery_id="delivery1", ad_id="ad_e",
                                      metric_name="confirmed_eligible_gift_claim", status=report.status))
    deliveries = [delivery, delivery] if duplicate_delivery else [delivery]
    package = SimpleNamespace(request={"campaign_id": "campaign_04", "as_of": "2026-12-01"},
                              eligible_scopes=[scope] if eligible else [], deliveries=deliveries,
                              advertisements=[EvidenceRecord("ads.sqlite", "ads", "ad_e",
                                                            {"ad_id": "ad_e", "campaign_id": "campaign_04", "ad_source": "campaign"})],
                              outcomes=reports)
    spec = next(s for s in load_registry(ROOT / "code/metric_registry/registries/registry-v1.0.0.json", project_root=ROOT).specifications
                if s.campaign_id == "campaign_04")
    return spec, package


@pytest.mark.parametrize(("updates", "expected"), [
    ({"reported_on": "2026-12-02"}, "not available by as_of"),
    ({"settles_on": None}, "no settlement by as_of"),
    ({"count": None}, "NULL count"),
    ({"measurement_definition": None}, "lacks a required measurement_definition"),
])
def test_metric_evidence_gate_rejects_future_null_and_missing_records(updates, expected):
    spec, package = _synthetic_evidence(updates)
    assert expected in evidence_blocker(spec, package)


def test_metric_evidence_gate_rejects_unsettled_ineligible_duplicate_and_repeated_evidence():
    from evidence.models import EvidenceStatus
    spec, package = _synthetic_evidence({"_status": EvidenceStatus.SETTLEMENT_UNKNOWN})
    assert "settlement_unknown" in evidence_blocker(spec, package)
    spec, package = _synthetic_evidence(eligible=False)
    assert "not linked to an eligible request scope" in evidence_blocker(spec, package)
    spec, package = _synthetic_evidence(duplicate_delivery=True)
    assert "Duplicate delivery IDs" in evidence_blocker(spec, package)
    spec, package = _synthetic_evidence(duplicate_report=True)
    assert "Repeated delivery/event reports" in evidence_blocker(spec, package)


class FakeRepository:
    def __init__(self, ads, limits):
        self.ads = ads
        self.limits = limits

    def ads_by_campaign(self, campaign_id):
        return [a for a in self.ads if a["campaign_id"] == campaign_id]

    def limits_for(self, scope_id, ad_id):
        return self.limits.get((scope_id, ad_id), [])


def _record(scope):
    return EvidenceRecord("case_scopes.sqlite", "case_scopes", scope["scope_id"], scope,
                          scope_id=scope["scope_id"])


def test_candidate_filter_requires_eligible_scope_campaign_ad_and_current_known_capacity():
    scopes = [
        {"scope_id": "eligible", "eligible": 1, "max_spend_usd": 60},
        {"scope_id": "ineligible", "eligible": 0, "max_spend_usd": 90},
        {"scope_id": "unknown", "eligible": None, "max_spend_usd": 50},
        {"scope_id": "missing_cap", "eligible": 1, "max_spend_usd": None},
    ]
    ads = [{"ad_id": "ad_01", "campaign_id": "campaign_03", "ad_source": "campaign"},
           {"ad_id": "ad_02", "campaign_id": "campaign_03", "ad_source": "peer"},
           {"ad_id": "ad_03", "campaign_id": "campaign_99", "ad_source": "campaign"},
           {"ad_id": "ad_04", "campaign_id": "campaign_03", "ad_source": "campaign"}]
    limits = {("eligible", "ad_01"): [{"limit_id": "lim", "effective_on": "2026-01-01", "reported_on": "2026-01-01",
                                                  "max_spend_usd": 40, "remaining_capacity": 3, "remaining_capacity_unit": "USD"}],
              ("ineligible", "ad_01"): [{"limit_id": "lim2", "effective_on": "2026-01-01", "reported_on": "2026-01-01",
                                                   "max_spend_usd": 40, "remaining_capacity": 3, "remaining_capacity_unit": "USD"}],
              ("eligible", "ad_02"): [{"limit_id": "lim3", "effective_on": "2026-01-01", "reported_on": "2026-01-01",
                                                   "max_spend_usd": 40, "remaining_capacity": 3, "remaining_capacity_unit": "USD"}],
              ("eligible", "ad_04"): [{"limit_id": "future", "effective_on": "2027-01-01", "reported_on": "2026-01-01",
                                                   "max_spend_usd": 40, "remaining_capacity": 3, "remaining_capacity_unit": "USD"}]}
    class Package:
        eligible_scopes = [_record(s) for s in (scopes[0], scopes[3])]
    req = parse_request(request_row())
    found, stats = CandidateFilter(FakeRepository(ads, limits)).find(req, Package())
    assert [(c.ad_id, c.scope["scope_id"], c.max_allocation_usd) for c in found] == [("ad_01", "eligible", Decimal("40"))]
    assert stats["excluded_missing_scope_cap"] == 2
    assert stats["excluded_missing_ad_limit"] >= 1
    assert stats["excluded_undocumented_capacity_unit"] == 0


def test_candidate_filter_rejects_null_capacity_zero_capacity_and_ambiguous_limits():
    ads = [{"ad_id": "ad_01", "campaign_id": "campaign_03", "ad_source": "campaign"}]
    scope = {"scope_id": "s1", "eligible": 1, "max_spend_usd": 100}
    base = {"effective_on": "2026-01-01", "reported_on": "2026-01-01", "max_spend_usd": 50}
    limits = {("s1", "ad_01"): [dict(base, limit_id="one", remaining_capacity=None),
                                  dict(base, limit_id="two", remaining_capacity=5)]}
    class Package:
        eligible_scopes = [_record(scope)]
    found, stats = CandidateFilter(FakeRepository(ads, limits)).find(parse_request(request_row()), Package())
    assert found == []
    assert stats["excluded_ambiguous_limit"] == 1


def test_candidate_filter_rejects_zero_capacity():
    ads = [{"ad_id": "ad_01", "campaign_id": "campaign_03", "ad_source": "campaign"}]
    scope = {"scope_id": "s1", "eligible": 1, "max_spend_usd": 100}
    limits = {("s1", "ad_01"): [{"limit_id": "zero", "effective_on": "2026-01-01", "reported_on": "2026-01-01",
                                  "max_spend_usd": 50, "remaining_capacity": 0}]}
    class Package:
        eligible_scopes = [_record(scope)]
    found, stats = CandidateFilter(FakeRepository(ads, limits)).find(parse_request(request_row()), Package())
    assert found == []
    assert stats["excluded_zero_capacity"] == 1


def test_candidate_filter_rejects_positive_capacity_without_explicit_usd_unit():
    ads = [{"ad_id": "ad_01", "campaign_id": "campaign_03", "ad_source": "campaign"}]
    scope = {"scope_id": "s1", "eligible": 1, "max_spend_usd": 100}
    limits = {("s1", "ad_01"): [{"limit_id": "unitless", "effective_on": "2026-01-01",
        "reported_on": "2026-01-01", "max_spend_usd": 50, "remaining_capacity": 7}]}
    class Package:
        eligible_scopes = [_record(scope)]
    found, stats = CandidateFilter(FakeRepository(ads, limits)).find(parse_request(request_row()), Package())
    assert found == []
    assert stats["excluded_undocumented_capacity_unit"] == 1


def test_candidate_filter_uses_latest_effective_published_limit_as_of_cutoff():
    ads = [{"ad_id": "ad_01", "campaign_id": "campaign_03", "ad_source": "campaign"}]
    scope = {"scope_id": "s1", "eligible": 1, "max_spend_usd": 100}
    limits = {("s1", "ad_01"): [
        {"limit_id": "provisional", "effective_on": "2026-01-01", "reported_on": "2026-01-01", "max_spend_usd": 50, "remaining_capacity": 5},
        {"limit_id": "updated-zero", "effective_on": "2026-02-01", "reported_on": "2026-02-01", "max_spend_usd": 0, "remaining_capacity": 0},
        {"limit_id": "future-release", "effective_on": "2026-07-01", "reported_on": "2026-06-01", "max_spend_usd": 80, "remaining_capacity": 8},
    ]}
    class Package:
        eligible_scopes = [_record(scope)]
    found, stats = CandidateFilter(FakeRepository(ads, limits)).find(parse_request(request_row()), Package())
    assert found == []
    assert stats["excluded_zero_capacity"] == 1


def test_real_candidate_audit_rejects_undocumented_capacity_for_sample_and_scored_requests():
    from evidence.repository import Repository
    repository = Repository(ROOT)
    selector = CandidateFilter(repository)
    sample = next(r for r in csv.DictReader(open(ROOT / "dataset/sample_marketing_requests.csv", encoding="utf-8-sig"))
                  if r["case_id"] == "case_01")
    sample_req = parse_request(sample)
    class SamplePackage:
        eligible_scopes = [_record(s) for s in repository.scopes_by_case(sample_req.case_id) if s["eligible"] == 1]
    sample_candidates, _ = selector.find(sample_req, SamplePackage())
    assert sample_candidates == []
    scored = list(csv.DictReader(open(ROOT / "dataset/marketing_requests.csv", encoding="utf-8-sig")))
    for raw in scored:
        req = parse_request(raw)
        class Package:
            eligible_scopes = [_record(s) for s in repository.scopes_by_case(req.case_id) if s["eligible"] == 1]
        candidates, _ = selector.find(req, Package())
        assert candidates == [], req.case_id


def test_recommendation_engine_requires_executable_candidate_evidence():
    engine = RecommendationEngine.__new__(RecommendationEngine)
    request = parse_request(request_row())
    candidate = type("C", (), {"ad_id": "ad_01", "scope": {"scope_id": "s1"},
                                "max_allocation_usd": Decimal("25"), "limit": {"limit_id": "l1"}})()
    assert engine._allocate(request, [candidate]) == []
    assert engine._allocate(request, [candidate, candidate]) == []
    executable = ExecutableCandidate(
        ad_id="ad_01", scope_id="s1", primary_value=Decimal("5"), direction="minimize",
        comparable_group="cost:USD/order:aligned-window", primary_status="confirmed", primary_settled=True,
        secondary_required=False, secondary_meets_limit=None, evidence_refs=("outcome_1", "delivery_1"),
        scope_max_spend_usd=Decimal("30"), ad_max_spend_usd=Decimal("25"), ad_capacity_usd=Decimal("20"))
    assert engine._allocate(request, [executable])[0]["allocation_usd"] == 20.0


def test_output_schema_json_escaping_unallocated_budget_and_overspend_guard():
    primary = {"name": "cost_per_outcome", "value": None, "unit": None, "status": "unavailable"}
    row = build_output_row("case_01", Decimal("10"), primary, None, [], "No allocation.",
                           placements=[("ad_01", "scope_1")])
    assert list(row) == OUTPUT_COLUMNS
    assert json.loads(row["allocations_json"]) == []
    decision = json.loads(row["decision_metrics_json"])[0]
    assert decision["primary"]["value"] is None
    assert set(decision) == {"ad_variant_id", "scope", "primary", "secondary"}
    assert set(decision["primary"]) == {"name", "value", "unit", "status"}
    validate_output_rows([row], {"case_01": Decimal("10")})
    bad = dict(row, allocations_json='[{"allocation_usd":11,"scope":{"scope_id":"s"},"ad_variant_id":"ad_1"}]')
    with pytest.raises(OutputValidationError):
        validate_output_rows([bad], {"case_01": Decimal("10")})


def test_sample_vertical_slice_retrieves_real_case_and_emits_valid_row():
    sample = next(r for r in csv.DictReader(open(ROOT / "dataset/sample_marketing_requests.csv", encoding="utf-8-sig"))
                  if r["case_id"] == "case_01")
    row, budget = RecommendationEngine(ROOT).process(sample)
    assert row["case_id"] == "case_01"
    assert Decimal(row["unallocated_budget_usd"]) == budget
    assert json.loads(row["allocations_json"]) == []
    assert "not calculable" in row["rationale"]
    assert "eligible scope/ad pairs" in row["rationale"]
    assert "lack an applicable limit" in row["rationale"]
    referenced_ids = {reference["source_id"] for reference in json.loads(row["evidence_refs_json"])}
    assert "secondary-report_05" not in referenced_ids
    assert "secondary-report_01" in referenced_ids


def test_real_video_segment_diagnostic_is_descriptive_and_proposes_controlled_test():
    case = next(r for r in csv.DictReader(open(ROOT / "dataset/sample_marketing_requests.csv", encoding="utf-8-sig"))
                if r["case_id"] == "case_34")
    row, _ = RecommendationEngine(ROOT).process(case)
    assert json.loads(row["allocations_json"]) == []
    creative = json.loads(row["creative_recommendations_json"])
    comparison = json.loads(row["comparisons_json"])
    refs = {r["source_id"]: r["detail"] for r in json.loads(row["evidence_refs_json"])}
    assert len(creative) == len(comparison) == 1
    assert creative[0]["reference"] == "4.00–7.80s"
    assert comparison[0]["status"] == "proposed"
    assert comparison[0]["comparison_id"] is None
    assert comparison[0]["fits_deadline"] is False
    assert "0.71" in comparison[0]["decision_rule"]
    assert "5.28" in comparison[0]["decision_rule"]
    assert "video-segment_443" in refs and "video-segment_473" in refs
    assert "not settled conversion or causal evidence" in refs["video-segment_473"]


def test_request_explicit_opening_test_uses_a_cutoff_available_video_segment():
    case = next(r for r in csv.DictReader(open(ROOT / "dataset/sample_marketing_requests.csv", encoding="utf-8-sig"))
                if r["case_id"] == "case_01")
    row, _ = RecommendationEngine(ROOT).process(case)
    creative = json.loads(row["creative_recommendations_json"])
    comparison = json.loads(row["comparisons_json"])
    refs = {r["source_id"]: r["detail"] for r in json.loads(row["evidence_refs_json"])}
    assert len(creative) == len(comparison) == 1
    assert creative[0]["ad_variant_id"] == "ad_13"
    assert creative[0]["reference"] == "3.00–4.00s"
    assert {"video-segment_01", "video-segment_02"}.issubset(refs)
    assert comparison[0]["fits_deadline"] is False


def test_as_of_mismatch_fails_closed_instead_of_reusing_other_cutoff_evidence():
    sample = next(r for r in csv.DictReader(open(ROOT / "dataset/sample_marketing_requests.csv", encoding="utf-8-sig"))
                  if r["case_id"] == "case_01")
    sample["as_of"] = "2026-06-06"
    row, _ = RecommendationEngine(ROOT).process(sample)
    assert json.loads(row["allocations_json"]) == []
    assert "retrieved request as_of does not match" in row["rationale"]
