from decimal import Decimal
from types import SimpleNamespace

import pytest

from evidence.models import EvidenceRecord
from recommendation.calculators import (
    build_default_calculators,
    calculate_cost_per_outcome,
    calculate_max_confirmed_outcomes,
    calculate_net_value,
)


def _package(*, spend="20", count=4):
    delivery = EvidenceRecord("delivery_report.sqlite", "delivery_report", "delivery-1",
                              {"spend_usd": spend}, delivery_id="delivery-1")
    outcome = EvidenceRecord("outcome_reports.sqlite", "outcome_reports", "report-1",
                             {"count": count}, delivery_id="delivery-1", metric_name="event")
    return SimpleNamespace(request={"campaign_id": "campaign_04"}, deliveries=[delivery],
                           outcomes=[outcome])


def _spec(objective="cost_per_outcome"):
    return SimpleNamespace(campaign_id="campaign_04", success_event="event", objective=objective,
                           metric_role="primary", metric_spec_id=f"{objective}-id")


def test_cost_per_outcome_uses_non_null_source_rows():
    assert calculate_cost_per_outcome(_spec(), _package()) == Decimal("5")


def test_max_confirmed_outcomes_uses_source_count():
    assert calculate_max_confirmed_outcomes(_spec("max_confirmed_outcomes"), _package(count=4)) == Decimal("4")


def test_calculators_reject_nulls_and_unsupported_net_value():
    with pytest.raises(ValueError, match="NULL"):
        calculate_cost_per_outcome(_spec(), _package(count=None))
    with pytest.raises(ValueError, match="authoritative source value"):
        calculate_net_value(_spec("net_value"), _package())


def test_default_calculator_registry_is_modular_and_does_not_auto_approve():
    cost = _spec()
    count = _spec("max_confirmed_outcomes")
    net = _spec("net_value")
    registry = SimpleNamespace(specifications=(cost, count, net))
    calculators = build_default_calculators(registry)
    assert set(calculators) == {cost.metric_spec_id, count.metric_spec_id}
