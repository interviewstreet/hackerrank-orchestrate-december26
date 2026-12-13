from decimal import Decimal
from types import SimpleNamespace

import pytest

from recommendation.calculators import (
    build_default_calculators,
    calculate_cost_per_outcome,
    calculate_max_confirmed_outcomes,
    calculate_net_value,
)
from test_primary_calculator_hardening import source_package, spec as _base_spec


def _spec(objective="cost_per_outcome"):
    return _base_spec(objective=objective, campaign_id="campaign_05", success_event="download")


def test_cost_per_outcome_uses_non_null_source_rows():
    assert calculate_cost_per_outcome(_spec(), source_package()) == Decimal("5")


def test_max_confirmed_outcomes_uses_source_count():
    assert calculate_max_confirmed_outcomes(_spec("max_confirmed_outcomes"), source_package()) == Decimal("4")


def test_calculators_reject_nulls_and_unsupported_net_value():
    with pytest.raises(ValueError, match="NULL"):
        calculate_cost_per_outcome(_spec(), source_package(outcomes=[{
            "report_id": "report-1", "delivery_id": "delivery-1", "count": None,
            "reported_on": "2026-11-20", "settles_on": "2026-11-21",
            "measurement_definition": "Final download", "stage": "outcome",
        }]))
    with pytest.raises(ValueError, match="authoritative source value"):
        calculate_net_value(_spec("net_value"), source_package())


def test_default_calculator_registry_is_modular_and_does_not_auto_approve():
    cost = _spec()
    count = _spec("max_confirmed_outcomes")
    net = _spec("net_value")
    registry = SimpleNamespace(specifications=(cost, count, net))
    calculators = build_default_calculators(registry)
    assert calculators == {}
