"""Writes `output.csv` and checks its format.

A row is built once, saved in the trace, and written to the CSV without any change.
"""

from __future__ import annotations

import csv
import io
import json
import os
from collections.abc import Callable, Mapping, Sequence
from fractions import Fraction
from math import floor
from pathlib import Path
from typing import Any

from .allocation import Plan
from .data import Row
from .findings import Findings
from .performance import CONFIRMED, PARTIAL, PENDING, UNAVAILABLE, Result, meets, metrics_entry
from .rules import BookingOption, WorstCase, of_kind
from .writer import Explanation

COLUMNS = (
    "case_id",
    "allocations_json",
    "unallocated_budget_usd",
    "decision_metrics_json",
    "creative_recommendations_json",
    "comparisons_json",
    "evidence_refs_json",
    "rationale",
)
STATUSES = {CONFIRMED, PENDING, UNAVAILABLE, PARTIAL, "projected"}


class OutputError(ValueError):
    """The output file does not follow the published format."""


# --- Building a row ---


def _number(value: Fraction | int) -> int | float:
    """Show 55 as 55 and 47.5 as 47.5. Amounts are already whole cents."""
    value = Fraction(value)
    return int(value) if value.denominator == 1 else round(float(value), 2)


def _compact(items: Sequence[Row]) -> str:
    return json.dumps(items, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _worst_case(rule: WorstCase, request: Row) -> Row:
    """The signed bounds of an audit that is still open."""
    allowed = floor(Fraction(request["secondary_limit_pct"]) * rule.total / 100) - rule.counted
    return {
        "best_case_value": round(100 * rule.counted / rule.total, 2),
        "worst_case_value": round(float(rule.percent), 2),
        "worst_case_meets_limit": meets(
            rule.percent, request["secondary_operator"], request["secondary_limit_pct"]
        ),
        "unresolved": rule.unresolved,
        "additional_tolerated": min(max(allowed, 0), rule.unresolved),
    }


def _forecasts(found: Findings, plan: Plan, row: Result) -> list[Row]:
    """Projected results, for requests that sell fixed blocks, slots or packages."""

    def entry(price: Fraction, outcomes: int, **more: Any) -> Row:
        return {**more, "price_usd": _number(price), "projected_outcomes": outcomes, "status": "projected"}

    forecasts = []
    if values := plan.projections.get(row.delivery_id):
        item = entry(values["price_usd"], values["projected_outcomes"])
        if "projected_net_value_usd" in values:
            item["projected_net_value_usd"] = _number(values["projected_net_value_usd"])
        forecasts.append(item)
    for option in of_kind(found.reading.rules, BookingOption):
        for buy in option.buys:
            if (buy.ad_id, buy.scope_id) == (row.ad_id, row.scope_id):
                forecasts.append(entry(buy.amount_usd, buy.outcomes, option=option.name))
    return forecasts


def _metrics(found: Findings) -> list[Row]:
    """One entry per approved placement, which is what the worked plans show."""
    request = found.case.request
    approved = [row for row in found.results if row.can_be_funded]
    places = [(row.ad_id, row.scope_id) for row in approved]
    entries = []
    for row in approved:
        entry = metrics_entry(row, request)
        if places.count((row.ad_id, row.scope_id)) > 1:
            entry["delivery_id"] = row.delivery_id  # batches that may not be added together
        if row.secondary.status == CONFIRMED:
            entry["secondary"] |= {"numerator": row.secondary.numerator, "denominator": row.secondary.denominator}
        if row.secondary.status == PENDING:
            for rule in of_kind(found.reading.rules, WorstCase):
                if rule.ad_id == row.ad_id:
                    entry["secondary"] |= _worst_case(rule, request)
        if forecasts := _forecasts(found, found.plan, row):
            entry["forecasts"] = forecasts
        entries.append(entry)
    return entries


def build_row(found: Findings, text: Explanation) -> dict[str, str]:
    """Return the eight columns of one plan, exactly as they go into the CSV."""
    plan = found.plan
    allocations = [
        {"ad_variant_id": ad_id, "scope": {"scope_id": scope_id}, "allocation_usd": _number(amount)}
        for (ad_id, scope_id), amount in plan.amounts.items()
    ]
    return {
        "case_id": found.case.id,
        "allocations_json": _compact(allocations),
        "unallocated_budget_usd": str(_number(plan.unallocated_usd)),
        "decision_metrics_json": _compact(_metrics(found)),
        "creative_recommendations_json": _compact(text.creative_recommendations),
        "comparisons_json": _compact(text.comparisons),
        "evidence_refs_json": _compact(text.evidence),
        "rationale": text.rationale,
    }


# --- Reading and writing the file ---


def read_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        return list(reader.fieldnames or ()), list(reader)


def write_csv(path: Path, rows: Sequence[Mapping[str, str]], requests: Mapping[str, Row]) -> None:
    """Write the file, read it back, and only then put it in place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    errors = check_file(temporary, requests)
    if read_rows(temporary)[1] != [dict(row) for row in rows]:
        errors.append("the file reads back differently")
    if errors:
        temporary.unlink()
        raise OutputError("; ".join(errors[:10]))
    os.replace(temporary, path)


# --- Checking the format ---

Check = Callable[[Any], bool]


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _amount(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _texts(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(map(_text, value))


def _scope(value: Any) -> bool:
    return isinstance(value, dict) and _text(value.get("scope_id"))


def _metric(value: Any) -> bool:
    """A confirmed metric has a value. Pending and missing ones have null, never zero."""
    if not isinstance(value, dict) or not _text(value.get("name")) or not _text(value.get("unit")):
        return False
    if value.get("status") not in STATUSES or "value" not in value:
        return False
    if value["status"] in (PENDING, UNAVAILABLE):
        return value["value"] is None
    return _amount(value["value"])


def _limited_metric(value: Any) -> bool:
    if not _metric(value) or value.get("operator") not in ("<=", ">=") or not _amount(value.get("limit")):
        return False
    passed = value.get("meets_limit", "missing")
    return isinstance(passed, bool) if value["status"] == CONFIRMED else passed is None


def _ad_or_null(value: Any) -> bool:
    return value is None or _text(value)


REQUIRED: dict[str, dict[str, Check]] = {
    "allocations_json": {
        "ad_variant_id": _text,
        "scope": _scope,
        "allocation_usd": lambda value: _amount(value) and value > 0,
    },
    "decision_metrics_json": {
        "ad_variant_id": _text,
        "scope": _scope,
        "primary": _metric,
        "secondary": _limited_metric,
    },
    "creative_recommendations_json": {"ad_variant_id": _ad_or_null, "element": _text, "proposed_change": _text},
    "comparisons_json": {"arms": _texts, "varied": _texts, "held_fixed": _texts},
    "evidence_refs_json": {"source_id": _text, "detail": _text},
}
BY_STATUS: dict[str, dict[str, Check]] = {
    "analyzed": {"comparison_id": _text, "finding": _text},
    "proposed": {"comparison_id": lambda value: value is None, "decision_rule": _text},
}


def _check_items(column: str, cell: str) -> tuple[list[str], list[Any]]:
    def no_constants(name: str) -> None:
        raise ValueError(f"{name} is not valid JSON")

    try:
        items = json.loads(cell, parse_constant=no_constants)
    except ValueError as error:
        return [f"{column} is not valid JSON: {error}"], []
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        return [f"{column} is not a list of objects"], []
    errors = []
    if json.dumps(items, ensure_ascii=False, separators=(",", ":")) != cell:
        errors.append(f"{column} is not compact JSON")
    for number, item in enumerate(items, start=1):
        required = dict(REQUIRED[column])
        if column == "comparisons_json":
            if item.get("status") not in BY_STATUS:
                errors.append(f"{column} entry {number}: unknown status")
                continue
            required |= BY_STATUS[item["status"]]
        for name, is_valid in required.items():
            if name not in item or not is_valid(item[name]):
                errors.append(f"{column} entry {number}: {name} is missing or not valid")
    return errors, items


def check_row(row: Mapping[str, str], request: Row) -> list[str]:
    """Return what is wrong with one row."""
    errors: list[str] = []
    allocations: list[Any] = []
    for column in REQUIRED:
        found, items = _check_items(column, row[column])
        errors += found
        if column == "allocations_json":
            allocations = [] if found else items
    if not row["rationale"].strip() or "\n" in row["rationale"]:
        errors.append("rationale is empty or has several lines")
    try:
        left = Fraction(row["unallocated_budget_usd"])
    except (ValueError, ZeroDivisionError):
        return [*errors, "unallocated_budget_usd is not a number"]
    if left < 0:
        errors.append("unallocated_budget_usd is negative")
    places = [(item["ad_variant_id"], item["scope"]["scope_id"]) for item in allocations]
    if len(set(places)) != len(places):
        errors.append("a placement is funded twice")
    if not errors:
        spent = sum(Fraction(str(item["allocation_usd"])) for item in allocations)
        if spent + left != Fraction(request["budget_usd"]):
            errors.append("the amounts do not add up to the budget")
    return errors


def check_file(path: Path, requests: Mapping[str, Row]) -> list[str]:
    """Return every format error in the file. An empty list means it is ready."""
    raw = path.read_bytes()
    errors = []
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ["the file is not UTF-8"]
    if raw.startswith(b"\xef\xbb\xbf"):
        errors.append("the file starts with a byte order mark")
    if b"\r" in raw:
        errors.append("the file has line endings other than LF")
    if not raw.endswith(b"\n"):
        errors.append("the last line has no line ending")

    records = list(csv.reader(io.StringIO(text, newline="")))
    if not records or tuple(records[0]) != COLUMNS:
        return [*errors, "the header is wrong"]
    rows = []
    for number, values in enumerate(records[1:], start=1):
        if len(values) != len(COLUMNS):
            errors.append(f"record {number} has {len(values)} columns")
        else:
            rows.append(dict(zip(COLUMNS, values)))
    ids = [row["case_id"] for row in rows]
    if len(set(ids)) != len(ids):
        errors.append("a case_id appears twice")
    if missing := [case_id for case_id in requests if case_id not in ids]:
        errors.append(f"{len(missing)} requests have no row, such as {missing[0]}")
    for row in rows:
        if row["case_id"] not in requests:
            errors.append(f"{row['case_id']} is not a request")
        else:
            errors += [f"{row['case_id']}: {error}" for error in check_row(row, requests[row["case_id"]])]
    return errors
