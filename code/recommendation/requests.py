from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any


class RequestValidationError(ValueError):
    """A request is missing or has malformed required fields."""


@dataclass(frozen=True)
class ParsedRequest:
    raw: dict[str, str]
    case_id: str
    campaign_id: str
    budget_usd: Decimal
    objective: str
    success_event: str
    as_of: date
    secondary_metric: str | None
    secondary_operator: str | None
    secondary_limit: Decimal | None
    question: str
    mentioned_ad_ids: tuple[str, ...]


def _required(row: dict[str, Any], key: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise RequestValidationError(f"{key} is required")
    return value.strip()


def parse_request(row: dict[str, Any]) -> ParsedRequest:
    """Parse only structured request fields; keep free text as source, not inferred truth."""
    case_id = _required(row, "case_id")
    campaign_id = _required(row, "campaign_id")
    objective = _required(row, "objective")
    success_event = _required(row, "success_event")
    try:
        budget = Decimal(_required(row, "budget_usd"))
    except (InvalidOperation, ValueError) as exc:
        raise RequestValidationError("budget_usd must be numeric") from exc
    if not budget.is_finite() or budget < 0:
        raise RequestValidationError("budget_usd must be a finite nonnegative number")
    as_of_raw = _required(row, "as_of")
    try:
        as_of = date.fromisoformat(as_of_raw[:10])
    except ValueError as exc:
        raise RequestValidationError("as_of must be an ISO date") from exc
    question = row.get("question") or ""
    if not isinstance(question, str):
        raise RequestValidationError("question must be text when provided")
    secondary_metric = (row.get("secondary_metric") or "").strip() or None
    secondary_operator = (row.get("secondary_operator") or "").strip() or None
    limit_raw = (row.get("secondary_limit_pct") or "").strip()
    secondary_limit: Decimal | None = None
    if secondary_metric:
        if secondary_operator not in {"<", "<=", "=", ">=", ">"}:
            raise RequestValidationError("a secondary metric requires a supported operator")
        if not limit_raw:
            raise RequestValidationError("a secondary metric requires a numeric limit")
        try:
            secondary_limit = Decimal(limit_raw)
        except InvalidOperation as exc:
            raise RequestValidationError("secondary_limit_pct must be numeric") from exc
        if not secondary_limit.is_finite():
            raise RequestValidationError("secondary_limit_pct must be finite")
    return ParsedRequest(
        raw=dict(row), case_id=case_id, campaign_id=campaign_id, budget_usd=budget,
        objective=objective, success_event=success_event, as_of=as_of,
        secondary_metric=secondary_metric, secondary_operator=secondary_operator,
        secondary_limit=secondary_limit, question=question,
        mentioned_ad_ids=tuple(dict.fromkeys(re.findall(r"\bad_\d+\b", question))),
    )
