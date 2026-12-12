from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from .requests import ParsedRequest


class VideoSegmentDiagnostic:
    """Build a descriptive, non-causal segment diagnostic only when the request asks for it."""

    def evaluate(self, request: ParsedRequest, package) -> tuple[list[dict], list[dict], list[dict]]:
        question = request.question.casefold()
        if "opening" not in question or not any(token in question for token in ("test", "edit")):
            return [], [], []

        eligible_scope_ids = {s.source_id for s in package.eligible_scopes if s.raw.get("eligible") == 1}
        campaign_ads = {
            a.raw["ad_id"]: a.raw
            for a in package.advertisements
            if a.raw.get("campaign_id") == request.campaign_id
            and a.raw.get("ad_source") == "campaign"
            and str(a.raw.get("media_path") or "").lower().endswith(".mp4")
        }
        deliveries = {
            d.source_id: d for d in package.deliveries
            if d.scope_id in eligible_scope_ids
            and d.ad_id in campaign_ads
            and campaign_ads[d.ad_id].get("campaign_id") == request.campaign_id
        }
        by_delivery: dict[str, list] = defaultdict(list)
        for report in package.video_segments:
            if report.delivery_id not in deliveries:
                continue
            reported_on = report.raw.get("reported_on")
            if not reported_on or reported_on > request.as_of.isoformat():
                continue
            if report.raw.get("cta_clicks") is None or not report.raw.get("playbacks_at_start"):
                continue
            by_delivery[report.delivery_id].append(report)

        possible = []
        for delivery_id, reports in by_delivery.items():
            opening = [r for r in reports if r.raw.get("segment_start_ms") == 0]
            later = [r for r in reports if (r.raw.get("segment_start_ms") or 0) > 0]
            if len(opening) != 1 or not later:
                continue
            rate = lambda r: Decimal(r.raw["cta_clicks"]) / Decimal(r.raw["playbacks_at_start"])
            max_rate = max(rate(r) for r in later)
            best = [r for r in later if rate(r) == max_rate]
            if len(best) == 1:
                possible.append((delivery_id, opening[0], best[0]))
        if len(possible) != 1:
            return [], [], []

        delivery_id, opening, later = possible[0]
        ad_id = deliveries[delivery_id].ad_id
        opening_rate = Decimal(opening.raw["cta_clicks"]) * 100 / Decimal(opening.raw["playbacks_at_start"])
        later_rate = Decimal(later.raw["cta_clicks"]) * 100 / Decimal(later.raw["playbacks_at_start"])
        opening_interval = self._interval(opening.raw)
        later_interval = self._interval(later.raw)
        opening_detail = (
            f"Descriptive segment diagnostic for {delivery_id}: {opening_interval} had "
            f"{opening.raw['cta_clicks']} CTA clicks / {opening.raw['playbacks_at_start']} playbacks at segment start "
            f"({opening_rate:.2f} clicks per 100); report published {opening.raw['reported_on']}. "
            "This is engagement only, not settled conversion or causal evidence."
        )
        later_detail = (
            f"Descriptive segment diagnostic for {delivery_id}: later segment {later_interval} had "
            f"{later.raw['cta_clicks']} CTA clicks / {later.raw['playbacks_at_start']} playbacks at segment start "
            f"({later_rate:.2f} clicks per 100); report published {later.raw['reported_on']}. "
            "This is engagement only, not settled conversion or causal evidence."
        )
        creative = [{
            "ad_variant_id": ad_id,
            "element": "video opening",
            "proposed_change": f"Test moving the later segment at {later_interval} to the opening; this is a test idea, not evidence of improved orders.",
            "reference": later_interval,
        }]
        proposed = {
            "status": "proposed",
            "comparison_id": None,
            "arms": [f"current opening {opening_interval}", f"later segment {later_interval} as opening"],
            "varied": ["opening segment only"],
            "held_fixed": ["ad copy", "CTA", "audience", "offer", "placement", "arm spend"],
            "decision_rule": (
                f"The as-of descriptive segment rates were {opening_rate:.2f} versus {later_rate:.2f} CTA clicks per 100; "
                "do not treat that difference as causal. Switch only if a controlled test lowers cost per confirmed "
                "qualifying outcome and the requested secondary limit passes after all required evidence settles."
            ),
        }
        deadline = request.raw.get("decision_deadline")
        if deadline and "seven_day" in (request.secondary_metric or ""):
            try:
                from datetime import date
                proposed["fits_deadline"] = request.as_of + timedelta(days=7) <= date.fromisoformat(deadline[:10])
            except ValueError:
                pass
        comparison = [proposed]
        refs = [
            {"source_id": opening.source_id, "detail": opening_detail},
            {"source_id": later.source_id, "detail": later_detail},
            {"source_id": delivery_id, "detail": f"Video delivery for campaign-owned ad {ad_id} on an eligible request scope; key-value linkage is observed, not FK-enforced."},
            {"source_id": ad_id, "detail": "Campaign-owned video ad selected for a descriptive segment review."},
        ]
        return creative, comparison, refs

    @staticmethod
    def _interval(raw: dict) -> str:
        start = Decimal(raw["segment_start_ms"]) / 1000
        end = Decimal(raw["segment_end_ms"]) / 1000
        return f"{start:.2f}–{end:.2f}s"
