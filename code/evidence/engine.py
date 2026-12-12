from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .cutoff import classify_report, delivery_is_historical
from .models import CaseEvidencePackage, EvidenceRecord, EvidenceReference, EvidenceStatus
from .repository import Repository

logger = logging.getLogger(__name__)


class EvidenceEngine:
    def __init__(self, repository_root: str | Path):
        self.repo = Repository(Path(repository_root))

    def build_case_evidence(self, case_id: str) -> CaseEvidencePackage:
        request = self.repo.requests.get(case_id)
        if request is None:
            raise KeyError(f"Unknown case_id: {case_id}")
        as_of, campaign_id = request["as_of"], request["campaign_id"]
        warnings: list[str] = []
        brief = self.repo.briefs.get(campaign_id)
        if brief is None: warnings.append(f"No campaign brief found for {campaign_id}.")
        if not self.repo.scopes_by_case(case_id):
            warnings.append(f"No scope records were found for request {case_id}.")
        scopes = self.repo.scopes_by_case(case_id)
        eligible, ineligible, unknown = [], [], []
        for scope in scopes:
            record = self._record("case_scopes.sqlite", "case_scopes", scope["scope_id"], scope, case_id=case_id, scope_id=scope["scope_id"])
            if scope["eligible"] == 1: eligible.append(record)
            elif scope["eligible"] == 0: ineligible.append(record)
            else:
                unknown.append(record)
                warnings.append(f"Scope {scope['scope_id']} has unknown eligibility.")
        deliveries: list[EvidenceRecord] = []
        outcomes: list[EvidenceRecord] = []
        secondary: list[EvidenceRecord] = []
        experiments: list[EvidenceRecord] = []
        videos: list[EvidenceRecord] = []
        refs: list[EvidenceReference] = []
        ids: set[str] = set()
        for scope in scopes:
            for row in self.repo.deliveries_by_scope(scope["scope_id"]):
                historical, why = delivery_is_historical(row["delivery_date"], as_of)
                if not historical:
                    warnings.append(f"Delivery {row['delivery_id']} excluded: {why}")
                    continue
                did = row["delivery_id"]
                if did in ids:
                    warnings.append(f"Duplicate delivery {did} reached through multiple scope records; duplicate suppressed.")
                    continue
                ids.add(did)
                deliveries.append(self._record("delivery_report.sqlite", "delivery_report", did, row, case_id=case_id, scope_id=scope["scope_id"], delivery_id=did, ad_id=row["ad_id"], status=EvidenceStatus.CONFIRMED, reason=why))
                for key, dest, database, table in (("outcomes", outcomes, "outcome_reports.sqlite", "outcome_reports"), ("secondary", secondary, "secondary_reports.sqlite", "secondary_reports"), ("video", videos, "video_segment_metrics.sqlite", "video_segment_metrics")):
                    reports = self.repo.records_by_delivery(key, did)
                    if not reports and key in ("outcomes", "secondary"):
                        warnings.append(f"No {key} report exists for delivery {did}; absence is unavailable, not zero.")
                    for report in reports:
                        status, reason = classify_report(reported_on=report.get("reported_on"), settles_on=report.get("settles_on"), as_of=as_of, settlement_required=(key in ("outcomes", "secondary")))
                        if key == "video" and report.get("reported_on") and report["reported_on"] > as_of:
                            status, reason = EvidenceStatus.PENDING, "Segment report was reported after cutoff."
                        elif key == "video":
                            status, reason = EvidenceStatus.CONFIRMED, "Segment report was reported by cutoff."
                        metric = report.get("event") or report.get("metric")
                        rid = report.get("report_id") or report.get("segment_report_id")
                        rec = self._record(database, table, rid, report, case_id=case_id, scope_id=scope["scope_id"], delivery_id=did, ad_id=row["ad_id"], metric_name=metric, status=status, reason=reason)
                        # Keep all retrieved evidence, including pending records, with status explicit.
                        dest.append(rec)
                        refs.append(EvidenceReference(database, table, str(rid), case_id, scope["scope_id"], did, row["ad_id"], metric, status, reason))
                        if status is not EvidenceStatus.CONFIRMED:
                            warnings.append(f"{table} record {rid} is {status.value}: {reason}")
                        if key == "outcomes" and not report.get("measurement_definition"):
                            warnings.append(f"Outcome record {rid} has no measurement_definition.")
        experiments = [self._record("ab_tests.sqlite", "ab_tests", f"{r['comparison_id']}|{r['arm_id']}|{r['delivery_id']}", r, delivery_id=r["delivery_id"], ad_id=None, status=(EvidenceStatus.CONFIRMED if r["reported_on"] <= as_of else EvidenceStatus.PENDING), reason=("Comparison record reported by cutoff." if r["reported_on"] <= as_of else "Comparison record reported after cutoff.")) for r in self.repo.experiments_for_deliveries(sorted(ids))]
        ads = self.repo.ads_by_ids(sorted({d.ad_id for d in deliveries if d.ad_id}))
        found_ads = {a["ad_id"] for a in ads}
        for missing_ad in sorted({d.ad_id for d in deliveries if d.ad_id} - found_ads):
            warnings.append(f"Delivery references missing ad catalog record {missing_ad}.")
        for ad in ads:
            if ad["campaign_id"] != campaign_id:
                warnings.append(f"Ad {ad['ad_id']} belongs to {ad['campaign_id']}, not request campaign {campaign_id}; retained as a peer/reference ad.")
        ad_records = [self._record("ads.sqlite", "ads", a["ad_id"], a, ad_id=a["ad_id"]) for a in ads]
        for record in deliveries:
            refs.append(EvidenceReference("delivery_report.sqlite", "delivery_report", record.source_id, case_id, record.scope_id, record.delivery_id, record.ad_id, None, record.status, record.reason))
        logger.info("Built evidence for %s: %d scopes, %d historical deliveries", case_id, len(scopes), len(deliveries))
        budget = float(request["budget_usd"]) if request.get("budget_usd") not in (None, "") else None
        return CaseEvidencePackage(request, brief, eligible, ineligible, unknown, deliveries, ad_records, outcomes, secondary, experiments, videos, refs, warnings, budget)

    @staticmethod
    def _record(database: str, table: str, source_id: Any, raw: dict[str, Any], **kwargs: Any) -> EvidenceRecord:
        return EvidenceRecord(database, table, str(source_id), raw, **kwargs)
