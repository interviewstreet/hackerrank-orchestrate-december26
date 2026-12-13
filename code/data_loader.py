from __future__ import annotations

import csv
import glob
import os
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Optional

from models import (
    ABTestRecord,
    AdCreative,
    AdLimit,
    CampaignBrief,
    CaseScope,
    DeliveryRecord,
    MarketingRequest,
    OutcomeReport,
    SecondaryReport,
    VideoSegmentMetric,
)


def _opt_float(val: str | float | int | None) -> Optional[float]:
    if val is None or val == "" or (isinstance(val, float) and val != val):
        return None
    return float(val)


def _opt_int(val: str | float | int | None) -> Optional[int]:
    if val is None or val == "" or (isinstance(val, float) and val != val):
        return None
    return int(float(val))


def parse_contribution_from_reason(reason: str) -> Optional[float]:
    m = re.search(r"Contribution is \$([0-9]+(?:\.[0-9]+)?)", reason, re.IGNORECASE)
    if m:
        return float(m.group(1))
    return None


def parse_question_ad_contributions(question: str, as_of: str) -> dict[str, float]:
    """Extract ad-specific signed contribution terms from question text if effective by as_of."""
    eff_match = re.search(r"effective on (\d{4}-\d{2}-\d{2})", question)
    if eff_match and eff_match.group(1) > as_of:
        return {}
    terms: dict[str, float] = {}
    # Pattern: "$22 per qualifying unit for ad_09 and $25 for ad_11"
    for m in re.finditer(
        r"\$([0-9]+(?:\.[0-9]+)?)\s*(?:per\s+qualifying\s+(?:unit|order)\s+)?for\s+(ad_\d+)",
        question,
        re.IGNORECASE,
    ):
        terms[m.group(2)] = float(m.group(1))
    return terms


def parse_test_pricing_from_question(question: str) -> dict[str, Optional[float] | Optional[str]]:
    """Extract test arm cost, one-time fee, and test result deadline if specified."""
    q = question
    arm_cost: Optional[float] = None
    fee: float = 0.0
    total_explicit: Optional[float] = None
    deadline: Optional[str] = None

    m_arm = re.search(r"\$([0-9]+(?:\.[0-9]+)?)\s+per\s+arm", q, re.IGNORECASE)
    if m_arm:
        arm_cost = float(m_arm.group(1))

    m_fee = re.search(r"(?:one-time|setup|production|creative|editing)?\s*fee\s+of\s+\$([0-9]+(?:\.[0-9]+)?)", q, re.IGNORECASE)
    if not m_fee:
        m_fee = re.search(r"\$([0-9]+(?:\.[0-9]+)?)\s+(?:one-time|setup|production|creative|editing)\s+fee", q, re.IGNORECASE)
    if m_fee:
        fee = float(m_fee.group(1))

    m_dl = re.search(r"(?:result|settle|settled|needed|use the result)\s+by\s+(\d{4}-\d{2}-\d{2})", q, re.IGNORECASE)
    if m_dl:
        deadline = m_dl.group(1)

    return {
        "arm_cost_usd": arm_cost,
        "fee_usd": fee,
        "total_explicit_usd": total_explicit,
        "test_deadline": deadline,
    }


class DatasetStore:
    def __init__(self, dataset_dir: str | Path = "dataset") -> None:
        self.dataset_dir = Path(dataset_dir).resolve()
        self.scored_requests: list[MarketingRequest] = []
        self.sample_requests: list[MarketingRequest] = []
        self.requests_by_id: dict[str, MarketingRequest] = {}
        self.briefs_by_campaign_id: dict[str, CampaignBrief] = {}

        self.scopes_by_id: dict[str, CaseScope] = {}
        self.scopes_by_case_id: dict[str, list[CaseScope]] = defaultdict(list)
        self.peer_scopes: list[CaseScope] = []

        self.ads_by_id: dict[str, AdCreative] = {}
        self.ads_by_campaign_id: dict[str, list[AdCreative]] = defaultdict(list)

        self.limits_by_scope_ad: dict[tuple[str, str], list[AdLimit]] = defaultdict(list)
        self.deliveries_by_id: dict[str, DeliveryRecord] = {}
        self.deliveries_by_scope_id: dict[str, list[DeliveryRecord]] = defaultdict(list)

        self.outcomes_by_delivery_id: dict[str, list[OutcomeReport]] = defaultdict(list)
        self.secondary_by_delivery_id: dict[str, list[SecondaryReport]] = defaultdict(list)

        self.ab_tests_by_delivery_id: dict[str, list[ABTestRecord]] = defaultdict(list)
        self.ab_tests_by_comparison_id: dict[str, list[ABTestRecord]] = defaultdict(list)
        self.video_segments_by_delivery_id: dict[str, list[VideoSegmentMetric]] = defaultdict(list)

        self._load_all()

    def _connect_ro(self, filename: str) -> sqlite3.Connection:
        db_path = self.dataset_dir / filename
        uri = f"file:{db_path.as_posix()}?mode=ro"
        return sqlite3.connect(uri, uri=True)

    def _load_requests_csv(self, filename: str) -> list[MarketingRequest]:
        path = self.dataset_dir / filename
        out: list[MarketingRequest] = []
        with open(path, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                req = MarketingRequest(
                    case_id=row["case_id"],
                    campaign_id=row["campaign_id"],
                    question=row["question"],
                    as_of=row["as_of"],
                    decision_deadline=row["decision_deadline"],
                    budget_usd=float(row["budget_usd"]),
                    objective=row["objective"],  # type: ignore[arg-type]
                    success_event=row["success_event"],
                    outcome_value_usd=_opt_float(row["outcome_value_usd"]),
                    incentive_cost_usd=_opt_float(row["incentive_cost_usd"]),
                    secondary_metric=row["secondary_metric"],
                    secondary_operator=row["secondary_operator"],  # type: ignore[arg-type]
                    secondary_limit_pct=float(row["secondary_limit_pct"]),
                )
                out.append(req)
                self.requests_by_id[req.case_id] = req
        return out

    def _load_briefs(self) -> None:
        for md_file in sorted(glob.glob(str(self.dataset_dir / "campaign_briefs" / "*.md"))):
            with open(md_file, "r", encoding="utf-8") as f:
                text = f.read()
            m_id = re.search(r"\*\*Campaign ID\*\*\s*`([^`]+)`", text)
            if not m_id:
                raise ValueError(f"Missing Campaign ID in brief: {md_file}")
            cid = m_id.group(1)
            first_line = text.splitlines()[0].lstrip("# ").strip() if text else cid
            self.briefs_by_campaign_id[cid] = CampaignBrief(
                campaign_id=cid,
                title=first_line,
                file_path=os.path.relpath(md_file, self.dataset_dir.parent),
                content=text,
            )

    def _load_all(self) -> None:
        self.scored_requests = self._load_requests_csv("marketing_requests.csv")
        self.sample_requests = self._load_requests_csv("sample_marketing_requests.csv")
        self._load_briefs()

        with self._connect_ro("case_scopes.sqlite") as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute("SELECT * FROM case_scopes"):
                sc = CaseScope(
                    scope_id=r["scope_id"],
                    case_id=r["case_id"],
                    country=r["country"],
                    region=r["region"],
                    audience=r["audience"],
                    platform=r["platform"],
                    channel=r["channel"],
                    device=r["device"],
                    os=r["os"],
                    language=r["language"],
                    age_band=r["age_band"],
                    eligible=r["eligible"],
                    max_spend_usd=r["max_spend_usd"],
                )
                self.scopes_by_id[sc.scope_id] = sc
                if sc.case_id:
                    self.scopes_by_case_id[sc.case_id].append(sc)
                else:
                    self.peer_scopes.append(sc)

        with self._connect_ro("ads.sqlite") as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute("SELECT * FROM ads"):
                raw_mp = r["media_path"] or ""
                paths = [p.strip() for p in raw_mp.split("\n") if p.strip()]
                ad = AdCreative(
                    ad_id=r["ad_id"],
                    campaign_id=r["campaign_id"],
                    ad_copy=r["ad_copy"],
                    cta=r["cta"],
                    media_path_raw=raw_mp,
                    media_paths=paths,
                    ad_source=r["ad_source"],
                    brand=r["brand"],
                )
                self.ads_by_id[ad.ad_id] = ad
                self.ads_by_campaign_id[ad.campaign_id].append(ad)

        with self._connect_ro("ad_limits.sqlite") as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute("SELECT * FROM ad_limits"):
                lim = AdLimit(
                    limit_id=r["limit_id"],
                    scope_id=r["scope_id"],
                    ad_id=r["ad_id"],
                    max_spend_usd=r["max_spend_usd"],
                    remaining_capacity=r["remaining_capacity"],
                    effective_on=r["effective_on"],
                    reported_on=r["reported_on"],
                    reason=r["reason"],
                    parsed_contribution_usd=parse_contribution_from_reason(r["reason"] or ""),
                )
                self.limits_by_scope_ad[(lim.scope_id, lim.ad_id)].append(lim)

        with self._connect_ro("delivery_report.sqlite") as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute("SELECT * FROM delivery_report"):
                d = DeliveryRecord(
                    delivery_id=r["delivery_id"],
                    scope_id=r["scope_id"],
                    delivery_date=r["delivery_date"],
                    impressions=r["impressions"],
                    clicks=r["clicks"],
                    interactions=r["interactions"],
                    video_starts=r["video_starts"],
                    spend_usd=float(r["spend_usd"]),
                    ad_id=r["ad_id"],
                )
                self.deliveries_by_id[d.delivery_id] = d
                self.deliveries_by_scope_id[d.scope_id].append(d)

        with self._connect_ro("outcome_reports.sqlite") as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute("SELECT * FROM outcome_reports"):
                o = OutcomeReport(
                    report_id=r["report_id"],
                    delivery_id=r["delivery_id"],
                    event=r["event"],
                    stage=r["stage"],
                    count=r["count"],
                    reported_on=r["reported_on"],
                    settles_on=r["settles_on"],
                    measurement_definition=r["measurement_definition"],
                )
                self.outcomes_by_delivery_id[o.delivery_id].append(o)

        with self._connect_ro("secondary_reports.sqlite") as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute("SELECT * FROM secondary_reports"):
                s = SecondaryReport(
                    report_id=r["report_id"],
                    delivery_id=r["delivery_id"],
                    metric=r["metric"],
                    numerator=r["numerator"],
                    denominator=r["denominator"],
                    window_days=r["window_days"],
                    reported_on=r["reported_on"],
                    settles_on=r["settles_on"],
                )
                self.secondary_by_delivery_id[s.delivery_id].append(s)

        with self._connect_ro("ab_tests.sqlite") as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute("SELECT * FROM ab_tests"):
                t = ABTestRecord(
                    comparison_id=r["comparison_id"],
                    arm_id=r["arm_id"],
                    delivery_id=r["delivery_id"],
                    assignment_method=r["assignment_method"],
                    changed_element=r["changed_element"],
                    held_fixed=r["held_fixed"],
                    reported_on=r["reported_on"],
                )
                self.ab_tests_by_delivery_id[t.delivery_id].append(t)
                self.ab_tests_by_comparison_id[t.comparison_id].append(t)

        with self._connect_ro("video_segment_metrics.sqlite") as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute("SELECT * FROM video_segment_metrics"):
                v = VideoSegmentMetric(
                    segment_report_id=r["segment_report_id"],
                    delivery_id=r["delivery_id"],
                    segment_start_ms=r["segment_start_ms"],
                    segment_end_ms=r["segment_end_ms"],
                    playbacks_at_start=r["playbacks_at_start"],
                    playbacks_at_end=r["playbacks_at_end"],
                    cta_clicks=r["cta_clicks"],
                    reported_on=r["reported_on"],
                )
                self.video_segments_by_delivery_id[v.delivery_id].append(v)

    def get_active_ad_limit(
        self, scope_id: str, ad_id: str, as_of: str, decision_deadline: str
    ) -> tuple[Optional[AdLimit], list[AdLimit]]:
        """Return (active_limit, excluded_or_superseded_limits) preserving all records."""
        all_lims = self.limits_by_scope_ad.get((scope_id, ad_id), [])
        valid = [
            lim
            for lim in all_lims
            if lim.reported_on <= as_of and lim.effective_on <= decision_deadline
        ]
        excluded = [lim for lim in all_lims if lim not in valid]
        if not valid:
            return None, excluded
        valid.sort(key=lambda x: (x.effective_on, x.reported_on, x.limit_id), reverse=True)
        return valid[0], excluded + valid[1:]

    def resolve_outcome_report(
        self, delivery_id: str, event: str, as_of: str
    ) -> tuple[Optional[OutcomeReport], list[OutcomeReport]]:
        """Filter reported_on <= as_of and return latest report for (delivery_id, event)."""
        candidates = [
            o
            for o in self.outcomes_by_delivery_id.get(delivery_id, [])
            if o.event == event and o.stage == "outcome"
        ]
        valid = [o for o in candidates if o.reported_on <= as_of]
        excluded = [o for o in candidates if o not in valid]
        if not valid:
            return None, excluded
        valid.sort(
            key=lambda x: (x.reported_on, x.count is not None, x.report_id),
            reverse=True,
        )
        return valid[0], excluded + valid[1:]

    def resolve_secondary_report(
        self, delivery_id: str, metric: str, as_of: str
    ) -> tuple[Optional[SecondaryReport], list[SecondaryReport]]:
        """Filter reported_on <= as_of and return latest report for (delivery_id, metric)."""
        candidates = [
            s for s in self.secondary_by_delivery_id.get(delivery_id, []) if s.metric == metric
        ]
        valid = [s for s in candidates if s.reported_on <= as_of]
        excluded = [s for s in candidates if s not in valid]
        if not valid:
            return None, excluded
        valid.sort(
            key=lambda x: (x.reported_on, x.numerator is not None, x.report_id),
            reverse=True,
        )
        return valid[0], excluded + valid[1:]
