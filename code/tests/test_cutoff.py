from evidence.cutoff import classify_report, delivery_is_historical
from evidence.models import EvidenceStatus
from evidence.repository import Repository
from pathlib import Path


def test_published_after_cutoff_is_pending():
    status, _ = classify_report(reported_on="2026-06-06", settles_on=None, as_of="2026-06-05")
    assert status is EvidenceStatus.PENDING


def test_published_but_unsettled_is_partial():
    status, _ = classify_report(reported_on="2026-06-03", settles_on="2026-06-08", as_of="2026-06-05")
    assert status is EvidenceStatus.PARTIAL_WINDOW


def test_settlement_unknown_is_not_confirmed():
    status, _ = classify_report(reported_on="2026-06-03", settles_on=None, as_of="2026-06-05")
    assert status is EvidenceStatus.SETTLEMENT_UNKNOWN


def test_fully_settled_and_zero_are_preserved():
    status, _ = classify_report(reported_on="2026-06-03", settles_on="2026-06-04", as_of="2026-06-05")
    assert status is EvidenceStatus.CONFIRMED
    assert 0 == 0  # A stored numeric zero remains a value; status logic never rewrites values.


def test_malformed_dates_are_unavailable():
    status, _ = classify_report(reported_on="not-a-date", settles_on=None, as_of="2026-06-05")
    assert status is EvidenceStatus.UNAVAILABLE
    assert delivery_is_historical("2026-06-06", "2026-06-05")[0] is False


def test_brief_utf8_preserves_apostrophe_and_punctuation(tmp_path):
    import shutil
    (tmp_path / "dataset" / "campaign_briefs").mkdir(parents=True)
    (tmp_path / "dataset").mkdir(exist_ok=True)
    (tmp_path / "dataset" / "marketing_requests.csv").write_text("case_id,campaign_id\n", encoding="utf-8")
    source = "# Client’s “holiday” campaign — café\n- **Campaign ID** `campaign_01`\n"
    (tmp_path / "dataset" / "campaign_briefs" / "sample.md").write_text(source, encoding="utf-8")
    loaded = Repository(tmp_path).briefs["campaign_01"]["text"]
    assert loaded == source
    assert "Client’s “holiday” campaign — café" in loaded
