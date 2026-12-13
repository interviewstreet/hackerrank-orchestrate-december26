from phase3d.audit import report_settled_by_cutoff, usable_settled_outcome


def outcome(**updates):
    row = {
        "count": 3,
        "measurement_definition": "Final unique qualifying outcomes after reconciliation.",
        "reported_on": "2026-11-10",
        "settles_on": "2026-11-20",
    }
    row.update(updates)
    return row


def test_settled_date_with_null_count_is_not_usable():
    row = outcome(count=None)
    assert report_settled_by_cutoff(row, "2026-12-01")
    assert not usable_settled_outcome(row, "2026-12-01")


def test_settled_date_with_open_qualification_review_is_not_usable():
    row = outcome(measurement_definition="Qualification review still open for this cohort.")
    assert report_settled_by_cutoff(row, "2026-12-01")
    assert not usable_settled_outcome(row, "2026-12-01")


def test_settled_date_with_finalized_outcome_is_usable():
    row = outcome(measurement_definition="Final attributed outcome after reconciliation.")
    assert usable_settled_outcome(row, "2026-12-01", accepted_definition_keys=("Final",), attribution_complete=True)


def test_future_settlement_is_not_settled_or_usable():
    row = outcome(settles_on="2026-12-02")
    assert not report_settled_by_cutoff(row, "2026-12-01")
    assert not usable_settled_outcome(row, "2026-12-01")


def test_missing_settlement_date_is_not_settled_or_usable():
    row = outcome(settles_on=None)
    assert not report_settled_by_cutoff(row, "2026-12-01")
    assert not usable_settled_outcome(row, "2026-12-01")


def test_snapshot_ambiguity_blocks_otherwise_valid_settled_outcome():
    assert not usable_settled_outcome(outcome(), "2026-12-01", snapshot_ambiguous=True)
