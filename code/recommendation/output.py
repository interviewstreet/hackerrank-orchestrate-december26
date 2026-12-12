from __future__ import annotations

import csv
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


OUTPUT_COLUMNS = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
                  "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]
JSON_COLUMNS = ["allocations_json", "decision_metrics_json", "creative_recommendations_json", "comparisons_json", "evidence_refs_json"]
DECISION_STATUSES = {"confirmed", "pending", "unavailable", "partial_window", "projected"}


class OutputValidationError(ValueError):
    pass


def build_output_row(case_id: str, budget: Decimal, primary: dict[str, Any], secondary: dict[str, Any] | None,
                     evidence_refs: list[dict], rationale: str, *, allocations: list[dict] | None = None,
                     creative: list[dict] | None = None, comparisons: list[dict] | None = None,
                     placements: list[tuple[str | None, str | None]] | None = None) -> dict[str, str]:
    placements = placements or []
    metrics = [{"ad_variant_id": ad_id, "scope": {"scope_id": scope_id} if scope_id else None,
                "primary": primary, "secondary": secondary} for ad_id, scope_id in placements]
    allocations = allocations or []
    spent = sum((Decimal(str(item["allocation_usd"])) for item in allocations), Decimal("0"))
    remaining = max(Decimal("0"), budget - spent)
    row = {
        "case_id": case_id,
        "allocations_json": _json(allocations),
        "unallocated_budget_usd": _money(remaining),
        "decision_metrics_json": _json(metrics),
        "creative_recommendations_json": _json(creative or []),
        "comparisons_json": _json(comparisons or []),
        "evidence_refs_json": _json(evidence_refs),
        "rationale": rationale,
    }
    return row


def validate_output_rows(rows: list[dict[str, str]], budgets: dict[str, Decimal]) -> None:
    seen: set[str] = set()
    for row in rows:
        if list(row) != OUTPUT_COLUMNS:
            raise OutputValidationError("output row does not match the exact required columns")
        case_id = row["case_id"]
        if not case_id or case_id in seen:
            raise OutputValidationError(f"missing or duplicate case_id: {case_id!r}")
        seen.add(case_id)
        try:
            remaining = Decimal(row["unallocated_budget_usd"])
        except InvalidOperation as exc:
            raise OutputValidationError(f"invalid unallocated budget for {case_id}") from exc
        if not remaining.is_finite() or remaining < 0:
            raise OutputValidationError(f"negative or invalid unallocated budget for {case_id}")
        spent = Decimal("0")
        for column in JSON_COLUMNS:
            try:
                value = json.loads(row[column])
            except json.JSONDecodeError as exc:
                raise OutputValidationError(f"invalid JSON in {column} for {case_id}") from exc
            if not isinstance(value, list):
                raise OutputValidationError(f"{column} must contain a JSON array for {case_id}")
            if column == "allocations_json":
                for allocation in value:
                    if set(allocation) != {"ad_variant_id", "scope", "allocation_usd"}:
                        raise OutputValidationError(f"allocation object has an invalid shape for {case_id}")
                    try:
                        amount = Decimal(str(allocation["allocation_usd"]))
                    except (KeyError, InvalidOperation) as exc:
                        raise OutputValidationError(f"invalid allocation for {case_id}") from exc
                    if not amount.is_finite() or amount < 0:
                        raise OutputValidationError(f"invalid allocation amount for {case_id}")
                    spent += amount
            elif column == "decision_metrics_json":
                for decision in value:
                    if set(decision) != {"ad_variant_id", "scope", "primary", "secondary"}:
                        raise OutputValidationError(f"decision metric object has an invalid shape for {case_id}")
                    for key in ("primary", "secondary"):
                        metric = decision[key]
                        if metric is None and key == "secondary":
                            continue
                        required = {"name", "value", "unit", "status"}
                        if key == "secondary":
                            required |= {"operator", "limit", "meets_limit"}
                        if set(metric) != required:
                            raise OutputValidationError(f"{key} metric has an invalid shape for {case_id}")
                        if metric["status"] not in DECISION_STATUSES:
                            raise OutputValidationError(f"unsupported metric status for {case_id}")
                        if metric["status"] in {"pending", "unavailable"} and metric["value"] is not None:
                            raise OutputValidationError(f"unavailable metric has a numeric value for {case_id}")
                        if key == "secondary" and metric["status"] != "confirmed" and metric["meets_limit"] is not None:
                            raise OutputValidationError(f"unconfirmed secondary evidence cannot establish limit compliance for {case_id}")
            elif column == "evidence_refs_json":
                for reference in value:
                    if set(reference) != {"source_id", "detail"} or not reference["source_id"] or not reference["detail"]:
                        raise OutputValidationError(f"evidence reference has an invalid shape for {case_id}")
        budget = budgets[case_id]
        if spent + remaining > budget + Decimal("0.01"):
            raise OutputValidationError(f"allocation exceeds request budget for {case_id}")
        if abs(spent + remaining - budget) > Decimal("0.01"):
            raise OutputValidationError(f"unallocated budget does not reconcile for {case_id}")


def write_output(path: str | Path, rows: list[dict[str, str]], budgets: dict[str, Decimal]) -> Path:
    validate_output_rows(rows, budgets)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=OUTPUT_COLUMNS, lineterminator="\n", extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)
    return path


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _money(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01")))
