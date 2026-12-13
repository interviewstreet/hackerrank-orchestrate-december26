from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from evidence.models import CaseEvidencePackage
from evidence.repository import Repository
from .requests import ParsedRequest


@dataclass(frozen=True)
class Candidate:
    ad_id: str
    scope: dict
    ad: dict
    limit: dict
    max_allocation_usd: Decimal


class CandidateFilter:
    """Select only campaign ads with an eligible request scope and explicit current capacity."""

    def __init__(self, repository: Repository):
        self.repo = repository
        self._limits_by_pair: dict[tuple[str, str], list[dict]] | None = None

    def _limits_for(self, scope_id: str, ad_id: str) -> list[dict]:
        if hasattr(self.repo, "all_ad_limits"):
            if self._limits_by_pair is None:
                grouped: dict[tuple[str, str], list[dict]] = {}
                for row in self.repo.all_ad_limits():
                    grouped.setdefault((row["scope_id"], row["ad_id"]), []).append(row)
                self._limits_by_pair = grouped
            return self._limits_by_pair.get((scope_id, ad_id), [])
        return self.repo.limits_for(scope_id, ad_id)

    def find(self, request: ParsedRequest, package: CaseEvidencePackage) -> tuple[list[Candidate], dict[str, int]]:
        stats = {"eligible_scopes": len(package.eligible_scopes), "campaign_ads": 0,
                 "scope_ad_pairs_examined": 0, "explicit_capacity_candidates": 0, "excluded_missing_scope_cap": 0,
                 "excluded_zero_scope_cap": 0,
                 "excluded_missing_ad_limit": 0, "excluded_unknown_capacity": 0,
                 "excluded_undocumented_capacity_unit": 0,
                 "excluded_ambiguous_limit": 0, "excluded_zero_capacity": 0}
        ads = [a for a in self.repo.ads_by_campaign(request.campaign_id)
               if a.get("ad_source") == "campaign" and a.get("campaign_id") == request.campaign_id]
        stats["campaign_ads"] = len(ads)
        candidates: list[Candidate] = []
        for scope_record in package.eligible_scopes:
            scope = scope_record.raw
            if scope.get("eligible") != 1:
                continue
            stats["scope_ad_pairs_examined"] += len(ads)
            scope_cap = self._money(scope.get("max_spend_usd"))
            if scope_cap is None:
                stats["excluded_missing_scope_cap"] += len(ads)
                continue
            if scope_cap <= 0:
                stats["excluded_zero_scope_cap"] += len(ads)
                continue
            for ad in ads:
                all_limits = self._limits_for(scope["scope_id"], ad["ad_id"])
                applicable = [x for x in all_limits if self._day(x.get("effective_on")) is not None
                              and self._day(x.get("reported_on")) is not None
                              and self._day(x["effective_on"]) <= request.as_of
                              and self._day(x["reported_on"]) <= request.as_of]
                if not applicable:
                    stats["excluded_missing_ad_limit"] += 1
                    continue
                # Limit rows are dated versions: use the latest effective, published row that
                # applies at the cutoff. A tie remains ambiguous; future releases are excluded.
                current_key = max((x["effective_on"], x["reported_on"]) for x in applicable)
                current_rows = [x for x in applicable if (x["effective_on"], x["reported_on"]) == current_key]
                if len(current_rows) != 1:
                    stats["excluded_ambiguous_limit"] += 1
                    continue
                limit = current_rows[0]
                max_spend = self._money(limit.get("max_spend_usd"))
                capacity = self._money(limit.get("remaining_capacity"))
                if max_spend is None or capacity is None:
                    stats["excluded_unknown_capacity"] += 1
                    continue
                if max_spend <= 0 or capacity <= 0:
                    stats["excluded_zero_capacity"] += 1
                    continue
                # remaining_capacity has no currency semantics unless the source row
                # explicitly documents USD. Never treat an arbitrary unit as money.
                if (limit.get("remaining_capacity_unit") or "").strip().upper() != "USD":
                    stats["excluded_undocumented_capacity_unit"] += 1
                    continue
                candidates.append(Candidate(ad["ad_id"], scope, ad, limit, min(scope_cap, max_spend)))
        candidates.sort(key=lambda c: (c.scope["scope_id"], c.ad_id, c.limit["limit_id"]))
        stats["explicit_capacity_candidates"] = len(candidates)
        return candidates, stats

    @staticmethod
    def _money(value) -> Decimal | None:
        if value in (None, ""):
            return None
        try:
            amount = Decimal(str(value))
        except InvalidOperation:
            return None
        return amount if amount.is_finite() else None

    @staticmethod
    def _day(value) -> date | None:
        if not isinstance(value, str):
            return None
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
