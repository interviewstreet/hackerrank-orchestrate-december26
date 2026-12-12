from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from evidence.engine import EvidenceEngine
from evidence.repository import Repository
from evidence.models import EvidenceStatus


def test_real_request_scope_delivery_and_ad_retrieval():
    repo = Repository(ROOT)
    request = next(iter(repo.requests.values()))
    scopes = repo.scopes_by_case(request["case_id"])
    assert scopes
    deliveries = repo.deliveries_by_scope(scopes[0]["scope_id"])
    if deliveries:
        assert repo.ads_by_ids([deliveries[0]["ad_id"]])
        assert repo.records_by_delivery("outcomes", deliveries[0]["delivery_id"]) is not None


def test_unknown_case():
    try:
        EvidenceEngine(ROOT).build_case_evidence("case_not_real")
    except KeyError:
        pass
    else:
        raise AssertionError("unknown case should raise KeyError")


def test_real_case_package_cutoff_and_serialization():
    package = EvidenceEngine(ROOT).build_case_evidence("case_36")
    assert package.request["case_id"] == "case_36"
    assert all(d.raw["delivery_date"] <= package.request["as_of"] for d in package.deliveries)
    assert all(r.status in EvidenceStatus for r in package.outcomes + package.secondary_reports)
    assert package.to_dict()["request"]["case_id"] == "case_36"
    assert package.evidence_references


def test_missing_reports_remain_empty_and_not_zero():
    package = EvidenceEngine(ROOT).build_case_evidence("case_36")
    # Absence stays represented by an empty report collection; no synthetic zero records are made.
    assert all("synthetic_zero" not in r.raw for r in package.outcomes)


def test_case36_integrity_warnings_and_no_duplicate_evidence():
    package = EvidenceEngine(ROOT).build_case_evidence("case_36")
    assert package.request["campaign_id"] == package.campaign_brief["campaign_id"] == "campaign_02"
    scope_ids = {r.scope_id for r in package.eligible_scopes + package.ineligible_scopes + package.unknown_eligibility_scopes}
    assert len(scope_ids) == len(package.eligible_scopes + package.ineligible_scopes + package.unknown_eligibility_scopes)
    delivery_ids = [r.source_id for r in package.deliveries]
    assert len(delivery_ids) == len(set(delivery_ids))
    for delivery in package.deliveries:
        assert delivery.scope_id in scope_ids
    ad_ids = {a.raw["ad_id"] for a in package.advertisements}
    assert all(d.ad_id in ad_ids for d in package.deliveries)
    assert all(a.raw["campaign_id"] == "campaign_02" for a in package.advertisements)
    for report in package.outcomes + package.secondary_reports:
        assert report.delivery_id in set(delivery_ids)
    source_ids = [r.source_id for r in package.outcomes + package.secondary_reports]
    assert len(source_ids) == len(set(source_ids))
    assert any("settlement_unknown" in warning for warning in package.warnings)
    assert any("measurement_definition" in warning for warning in package.warnings)
    assert package.request_budget_usd == float(package.request["budget_usd"])
    assert all("spend_usd" in d.raw for d in package.deliveries)


def test_temporal_cases_and_optional_empty_evidence():
    engine = EvidenceEngine(ROOT)
    for case_id in ("case_36", "case_37", "case_38"):
        package = engine.build_case_evidence(case_id)
        cutoff = package.request["as_of"]
        assert all(d.raw["delivery_date"] <= cutoff for d in package.deliveries)
        assert all(r.raw["reported_on"] <= cutoff for r in package.outcomes + package.secondary_reports if r.status not in (EvidenceStatus.PENDING,))
        # No experiment/video rows are valid empty results and are represented as [] without failure warnings.
        if not package.experiments:
            assert not any("experiment retrieval failed" in w for w in package.warnings)


def test_historical_delivery_spend_and_new_budget_are_separate():
    package = EvidenceEngine(ROOT).build_case_evidence("case_36")
    assert package.request_budget_usd == float(package.request["budget_usd"])
    assert all(d.raw["spend_usd"] != package.request_budget_usd for d in package.deliveries)
    assert all("allocation_usd" not in d.raw for d in package.deliveries)
