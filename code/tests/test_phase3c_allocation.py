from decimal import Decimal

import pytest

from phase3c.allocation import ExecutableCandidate, allocate_budget


def candidate(ad="ad_1", scope="scope_1", value="4.5", **updates):
    data = dict(ad_id=ad, scope_id=scope, primary_value=Decimal(value), direction="minimize",
                comparable_group="cost:USD/confirmed_order:window-30d:v1", primary_status="confirmed",
                primary_settled=True, secondary_required=True, secondary_meets_limit=True,
                evidence_refs=("outcome-report_1", "delivery_1"), scope_max_spend_usd=Decimal("100"),
                ad_max_spend_usd=Decimal("60"), ad_capacity_usd=Decimal("50"))
    data.update(updates)
    return ExecutableCandidate(**data)


def test_valid_unique_candidate_allocates_with_partial_budget():
    result = allocate_budget(Decimal("80"), [candidate()])
    assert result.allocations[0]["allocation_usd"] == 50.0
    assert result.unallocated_budget_usd == Decimal("30")


@pytest.mark.parametrize("changes", [
    {"primary_status": "pending"}, {"primary_settled": False},
    {"secondary_meets_limit": None}, {"secondary_meets_limit": False},
    {"evidence_refs": ()}, {"comparable_group": ""}, {"ad_capacity_usd": None},
    {"primary_value": Decimal("NaN")}, {"ad_capacity_usd": 50.0},
])
def test_incomplete_metric_or_constraint_evidence_blocks(changes):
    result = allocate_budget(Decimal("80"), [candidate(**changes)])
    assert result.allocations == ()
    assert result.unallocated_budget_usd == Decimal("80")


def test_secondary_constraint_can_be_absent_only_when_not_requested():
    result = allocate_budget(Decimal("80"), [candidate(secondary_required=False, secondary_meets_limit=None)])
    assert result.allocations


def test_scope_and_ad_spend_limits_are_both_respected():
    item = candidate(scope_max_spend_usd=Decimal("12"), ad_max_spend_usd=Decimal("9"), ad_capacity_usd=Decimal("50"))
    result = allocate_budget(Decimal("80"), [item])
    assert result.allocations[0]["allocation_usd"] == 9.0
    assert result.unallocated_budget_usd == Decimal("71")


def test_identical_duplicate_candidate_pair_collapses_to_one_allocation():
    result = allocate_budget(Decimal("80"), [candidate(), candidate()])
    assert len(result.allocations) == 1


def test_conflicting_duplicate_candidate_pair_is_excluded_deterministically():
    a = allocate_budget(Decimal("80"), [candidate(), candidate(value="5")])
    b = allocate_budget(Decimal("80"), [candidate(value="5"), candidate()])
    assert a == b
    assert a.allocations == ()


def test_top_performance_tie_is_not_arbitrarily_split():
    result = allocate_budget(Decimal("80"), [candidate(), candidate(ad="ad_2")])
    assert result.allocations == ()
    assert result.unallocated_budget_usd == Decimal("80")
    assert "tied" in result.reason


def test_incomparable_candidates_are_not_ranked():
    result = allocate_budget(Decimal("80"), [candidate(), candidate(ad="ad_2", comparable_group="other-window")])
    assert result.allocations == ()
    assert "not in one comparable group" in result.reason


def test_budget_must_be_finite_and_nonnegative():
    with pytest.raises(ValueError):
        allocate_budget(Decimal("-1"), [])
    with pytest.raises(ValueError):
        allocate_budget(Decimal("NaN"), [])


def test_no_overspend_and_reproducible_result():
    eligible = [candidate(ad="ad_2", value="3"), candidate(ad="ad_1", value="8")]
    a = allocate_budget(Decimal("17"), eligible)
    b = allocate_budget(Decimal("17"), reversed(eligible))
    assert a == b
    assert sum(Decimal(str(x["allocation_usd"])) for x in a.allocations) <= Decimal("17")
    assert sum(Decimal(str(x["allocation_usd"])) for x in a.allocations) + a.unallocated_budget_usd == Decimal("17")
