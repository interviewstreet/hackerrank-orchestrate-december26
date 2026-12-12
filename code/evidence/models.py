from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from enum import Enum
from typing import Any


class EvidenceStatus(str, Enum):
    CONFIRMED = "confirmed"
    PARTIAL_WINDOW = "partial_window"
    PENDING = "pending"
    SETTLEMENT_UNKNOWN = "settlement_unknown"
    UNAVAILABLE = "unavailable"


@dataclass
class EvidenceReference:
    source_database: str
    source_table: str
    source_id: str
    case_id: str | None = None
    scope_id: str | None = None
    delivery_id: str | None = None
    ad_id: str | None = None
    metric_name: str | None = None
    status: EvidenceStatus | None = None
    reason: str | None = None


@dataclass
class EvidenceRecord:
    source_database: str
    source_table: str
    source_id: str
    raw: dict[str, Any]
    case_id: str | None = None
    scope_id: str | None = None
    delivery_id: str | None = None
    ad_id: str | None = None
    metric_name: str | None = None
    status: EvidenceStatus | None = None
    reason: str | None = None


@dataclass
class CaseEvidencePackage:
    request: dict[str, Any]
    campaign_brief: dict[str, Any] | None
    eligible_scopes: list[EvidenceRecord]
    ineligible_scopes: list[EvidenceRecord]
    unknown_eligibility_scopes: list[EvidenceRecord]
    deliveries: list[EvidenceRecord]
    advertisements: list[EvidenceRecord]
    outcomes: list[EvidenceRecord]
    secondary_reports: list[EvidenceRecord]
    experiments: list[EvidenceRecord]
    video_segments: list[EvidenceRecord]
    evidence_references: list[EvidenceReference]
    warnings: list[str] = field(default_factory=list)
    request_budget_usd: float | None = None

    def to_dict(self) -> dict[str, Any]:
        def convert(obj: Any) -> Any:
            if isinstance(obj, Enum): return obj.value
            if is_dataclass(obj): return {k: convert(v) for k, v in asdict(obj).items()}
            if isinstance(obj, list): return [convert(x) for x in obj]
            if isinstance(obj, dict): return {k: convert(v) for k, v in obj.items()}
            return obj
        return convert(self)

    def to_json(self, *, indent: int = 2) -> str:
        import json
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False, sort_keys=True)
