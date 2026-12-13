#!/usr/bin/env python3
"""
Evidence-based campaign allocation baseline.

Run from repository root:
    python code/main.py
"""

import csv
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "dataset"
OUTPUT = ROOT / "output.csv"

OUTPUT_FIELDS = [
    "case_id",
    "allocations_json",
    "unallocated_budget_usd",
    "decision_metrics_json",
    "creative_recommendations_json",
    "comparisons_json",
    "evidence_refs_json",
    "rationale",
]

DB_FILES = {
    "scopes": "case_scopes.sqlite",
    "ads": "ads.sqlite",
    "delivery": "delivery_report.sqlite",
    "outcomes": "outcome_reports.sqlite",
    "secondary": "secondary_reports.sqlite",
    "limits": "ad_limits.sqlite",
    "tests": "ab_tests.sqlite",
    "video": "video_segment_metrics.sqlite",
}


def load_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_table(db_name, table):
    path = DATA / db_name

    if not path.exists():
        return []

    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row

        try:
            return [dict(row) for row in conn.execute(
                f"SELECT * FROM {table}"
            )]
        except sqlite3.Error:
            return []


def num(value, default=0.0):
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def valid_by_cutoff(row, cutoff):
    reported = str(row.get("reported_on") or "")[:10]
    settled = str(row.get("settles_on") or "")[:10]

    if reported and cutoff and reported > cutoff:
        return False

    if settled and cutoff and settled > cutoff:
        return False

    return True


def parse_signed_unit_value(question, ad_id):
    patterns = [
        rf"\$\s*([0-9]+(?:\.[0-9]+)?)\s*(?:per|/)\s*(?:qualifying\s+)?units?\s*(?:sold\s*)?(?:for\s*)?{re.escape(ad_id)}",

        rf"{re.escape(ad_id)}[^.\n$]{{0,80}}\$\s*([0-9]+(?:\.[0-9]+)?)\s*(?:per|/)\s*(?:qualifying\s+)?units?",

        rf"\$\s*([0-9]+(?:\.[0-9]+)?)\s*(?:per|/)\s*(?:qualifying\s+)?unit[^.\n]{{0,50}}{re.escape(ad_id)}",
    ]

    for pattern in patterns:
        match = re.search(pattern, question, flags=re.I)

        if match:
            return float(match.group(1))

    return None


def json_cell(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":")
    )


def main():

    requests = load_csv(DATA / "marketing_requests.csv")

    scopes = load_table(
        DB_FILES["scopes"],
        "case_scopes"
    )

    ads = load_table(
        DB_FILES["ads"],
        "ads"
    )

    deliveries = load_table(
        DB_FILES["delivery"],
        "delivery_report"
    )

    outcomes = load_table(
        DB_FILES["outcomes"],
        "outcome_reports"
    )

    secondary = load_table(
        DB_FILES["secondary"],
        "secondary_reports"
    )

    limits = load_table(
        DB_FILES["limits"],
        "ad_limits"
    )

    tests = load_table(
        DB_FILES["tests"],
        "ab_tests"
    )

    video = load_table(
        DB_FILES["video"],
        "video_segment_metrics"
    )

    scopes_by_case = defaultdict(list)

    for scope in scopes:
        scopes_by_case[str(scope.get("case_id"))].append(scope)

    ads_by_campaign = defaultdict(list)
    ads_by_id = {}

    for ad in ads:
        ads_by_campaign[str(ad.get("campaign_id"))].append(ad)
        ads_by_id[str(ad.get("ad_id"))] = ad

    deliveries_by_pair = defaultdict(list)
    deliveries_by_id = {}

    for delivery in deliveries:

        pair = (
            str(delivery.get("ad_id")),
            str(delivery.get("scope_id"))
        )

        deliveries_by_pair[pair].append(delivery)

        deliveries_by_id[
            str(delivery.get("delivery_id"))
        ] = delivery

    outcomes_by_delivery = defaultdict(list)

    for outcome in outcomes:
        outcomes_by_delivery[
            str(outcome.get("delivery_id"))
        ].append(outcome)

    secondary_by_delivery = defaultdict(list)

    for report in secondary:
        secondary_by_delivery[
            str(report.get("delivery_id"))
        ].append(report)

    limits_by_pair = defaultdict(list)

    for limit in limits:

        pair = (
            str(limit.get("ad_id")),
            str(limit.get("scope_id"))
        )

        limits_by_pair[pair].append(limit)

    tests_by_campaign = defaultdict(list)

    for test in tests:

        delivery = deliveries_by_id.get(
            str(test.get("delivery_id"))
        )

        if delivery:

            ad = ads_by_id.get(
                str(delivery.get("ad_id"))
            )

            if ad:
                tests_by_campaign[
                    str(ad.get("campaign_id"))
                ].append(test)

    output_rows = []

    for req in requests:

        case_id = req.get("case_id", "")
        campaign_id = req.get("campaign_id", "")

        cutoff = (req.get("as_of") or "")[:10]

        budget = max(
            0.0,
            num(req.get("budget_usd"))
        )

        objective = (
            req.get("objective") or ""
        ).lower()

        event_name = (
            req.get("success_event") or ""
        ).strip()

        secondary_name = (
            req.get("secondary_metric") or ""
        ).strip()

        secondary_operator = (
            req.get("secondary_operator") or ""
        ).strip()

        secondary_limit = num(
            req.get("secondary_limit_pct"),
            float("nan")
        )

        eligible_scopes = [
            scope
            for scope in scopes_by_case.get(case_id, [])
            if int(num(scope.get("eligible"))) == 1
        ]

        campaign_ads = ads_by_campaign.get(
            campaign_id,
            []
        )

        candidate_rows = []
        evidence = []
        metrics = []
        blocked_reasons = []

        for scope in eligible_scopes:

            scope_id = str(scope.get("scope_id"))

            scope_cap = num(
                scope.get("max_spend_usd"),
                budget
            )

            if scope_cap <= 0:
                continue

            for ad in campaign_ads:

                ad_id = str(ad.get("ad_id"))

                history = [
                    delivery
                    for delivery in deliveries_by_pair.get(
                        (ad_id, scope_id),
                        []
                    )
                    if str(
                        delivery.get("delivery_date") or ""
                    )[:10] <= cutoff
                ]

                if not history:
                    continue

                spend = sum(
                    num(d.get("spend_usd"))
                    for d in history
                )

                impressions = sum(
                    num(d.get("impressions"))
                    for d in history
                )

                clicks = sum(
                    num(d.get("clicks"))
                    for d in history
                )

                primary_count = 0.0
                primary_available = False

                sec_num = 0.0
                sec_den = 0.0
                sec_available = False

                used_delivery_ids = []

                for delivery in history:

                    delivery_id = str(
                        delivery.get("delivery_id")
                    )

                    used_delivery_ids.append(delivery_id)

                    for report in outcomes_by_delivery.get(
                        delivery_id,
                        []
                    ):

                        if (
                            valid_by_cutoff(report, cutoff)
                            and str(report.get("event") or "").strip()
                            == event_name
                        ):

                            primary_count += num(
                                report.get("count")
                            )

                            primary_available = True

                    for report in secondary_by_delivery.get(
                        delivery_id,
                        []
                    ):

                        if (
                            valid_by_cutoff(report, cutoff)
                            and str(report.get("metric") or "").strip()
                            == secondary_name
                        ):

                            sec_num += num(
                                report.get("numerator")
                            )

                            sec_den += num(
                                report.get("denominator")
                            )

                            sec_available = True

                secondary_value = (
                    100.0 * sec_num / sec_den
                    if sec_den > 0
                    else None
                )

                secondary_pass = None

                if (
                    secondary_value is not None
                    and secondary_name
                    and secondary_operator
                ):

                    if secondary_operator == "<=":
                        secondary_pass = (
                            secondary_value <= secondary_limit
                        )

                    elif secondary_operator == ">=":
                        secondary_pass = (
                            secondary_value >= secondary_limit
                        )

                    elif secondary_operator == "<":
                        secondary_pass = (
                            secondary_value < secondary_limit
                        )

                    elif secondary_operator == ">":
                        secondary_pass = (
                            secondary_value > secondary_limit
                        )

                limit_rows = [
                    limit
                    for limit in limits_by_pair.get(
                        (ad_id, scope_id),
                        []
                    )
                    if (
                        not limit.get("effective_on")
                        or str(limit["effective_on"])[:10] <= cutoff
                    )
                    and (
                        not limit.get("reported_on")
                        or str(limit["reported_on"])[:10] <= cutoff
                    )
                ]

                ad_cap = budget
                remaining_capacity = None

                for limit in limit_rows:

                    if limit.get("max_spend_usd") is not None:

                        ad_cap = min(
                            ad_cap,
                            num(limit.get("max_spend_usd"), budget)
                        )

                    if limit.get("remaining_capacity") is not None:

                        cap = num(
                            limit.get("remaining_capacity")
                        )

                        remaining_capacity = (
                            cap
                            if remaining_capacity is None
                            else min(remaining_capacity, cap)
                        )

                if secondary_pass is False:

                    blocked_reasons.append(
                        f"{ad_id}/{scope_id} fails {secondary_name} limit"
                    )

                    continue

                if (
                    not primary_available
                    or primary_count <= 0
                    or spend <= 0
                ):
                    continue

                cost_per_outcome = spend / primary_count

                value = num(
                    req.get("outcome_value_usd")
                )

                incentive = num(
                    req.get("incentive_cost_usd")
                )

                signed_value = parse_signed_unit_value(
                    req.get("question", ""),
                    ad_id
                )

                if signed_value is not None:
                    value = signed_value

                if (
                    objective == "net_value"
                    and value > 0
                ):

                    unit_net_value = value - incentive

                    score = (
                        unit_net_value / cost_per_outcome
                        if cost_per_outcome > 0
                        else 0
                    )

                else:

                    score = (
                        1.0 / cost_per_outcome
                        if cost_per_outcome > 0
                        else 0
                    )

                # FIX: historical spend is not subtracted from
                # the new request's budget.

                spend_room = ad_cap

                if (
                    remaining_capacity is not None
                    and primary_count > 0
                ):

                    spend_room = min(
                        spend_room,
                        remaining_capacity * cost_per_outcome
                    )

                spend_room = min(
                    spend_room,
                    scope_cap,
                    budget
                )

                if spend_room <= 0:
                    continue

                candidate_rows.append({

                    "ad_id": ad_id,
                    "scope_id": scope_id,
                    "score": score,
                    "cpa": cost_per_outcome,
                    "primary": primary_count,
                    "secondary": secondary_value,
                    "secondary_pass": secondary_pass,
                    "spend_room": spend_room,
                    "impressions": impressions,
                    "clicks": clicks,
                    "delivery_ids": used_delivery_ids,
                    "scope": scope,

                })

                evidence.append({

                    "source_id": (
                        f"delivery_report:{ad_id}:{scope_id}"
                    ),

                    "detail": (
                        f"Historical spend ${spend:.2f}, "
                        f"{primary_count:g} matching "
                        f"{event_name} outcomes by {cutoff}."
                    )

                })

                if sec_available:

                    evidence.append({

                        "source_id": (
                            f"secondary_reports:{ad_id}:{scope_id}"
                        ),

                        "detail": (
                            f"{secondary_name}: "
                            f"{sec_num:g}/{sec_den:g} "
                            f"= {secondary_value:.2f}%."
                        )

                    })

        candidate_rows.sort(
            key=lambda x: x["score"],
            reverse=True
        )

        allocations = []
        remaining = budget

        # FIX: enforce cumulative scope limits when allocating
        # to multiple ads in the same scope.

        scope_remaining = {
            str(scope.get("scope_id")): num(
                scope.get("max_spend_usd"),
                budget
            )
            for scope in eligible_scopes
        }

        for candidate in candidate_rows:

            if remaining <= 0.009:
                break

            scope_id = candidate["scope_id"]

            amount = min(
                remaining,
                candidate["spend_room"],
                scope_remaining.get(scope_id, budget)
            )

            if amount <= 0.009:
                continue

            allocations.append({

                "ad_variant_id": candidate["ad_id"],

                "scope": {
                    "scope_id": scope_id
                },

                "allocation_usd": round(amount, 2)

            })

            remaining -= amount

            scope_remaining[scope_id] = max(
                0.0,
                scope_remaining.get(scope_id, budget) - amount
            )

            metrics.append({

                "ad_variant_id": candidate["ad_id"],

                "scope_id": scope_id,

                "primary_metric": {

                    "name": event_name,

                    "value": round(
                        candidate["primary"],
                        4
                    ),

                    "unit": "outcomes",

                    "status": "confirmed"

                },

                "cost_per_outcome_usd": round(
                    candidate["cpa"],
                    4
                ),

                "secondary_metric": {

                    "name": secondary_name,

                    "value": (
                        round(candidate["secondary"], 4)
                        if candidate["secondary"] is not None
                        else None
                    ),

                    "unit": "percent",

                    "operator": secondary_operator or None,

                    "limit": (
                        secondary_limit
                        if secondary_name
                        else None
                    ),

                    "meets_limit": candidate["secondary_pass"],

                    "status": (
                        "confirmed"
                        if candidate["secondary"] is not None
                        else "unavailable"
                    )

                }

            })

        comparisons = []

        for test in tests_by_campaign.get(
            campaign_id,
            []
        ):

            if valid_by_cutoff(test, cutoff):

                comparisons.append({

                    "status": "analyzed",

                    "comparison_id": test.get("comparison_id"),

                    "arms": [{

                        "arm_id": test.get("arm_id"),

                        "delivery_id": test.get("delivery_id")

                    }],

                    "varied": test.get("changed_element"),

                    "held_fixed": test.get("held_fixed")

                })

        creative = []

        if not candidate_rows:

            rationale = (
                "No eligible ad/scope combination had settled, "
                "cutoff-eligible primary-outcome evidence and "
                "positive spend capacity. Budget is held rather "
                "than assigning unsupported spend."
            )

        else:

            rationale = (
                f"Ranked eligible ad/scope combinations using "
                f"historical cost per {event_name}; applied "
                "available ad and scope caps and the "
                "secondary-metric limit where measured. "
                "Any unsupported or capped budget remains unallocated."
            )

        if blocked_reasons:

            rationale += (
                " Excluded: "
                + "; ".join(blocked_reasons[:3])
                + "."
            )

        output_rows.append({

            "case_id": case_id,

            "allocations_json": json_cell(
                allocations
            ),

            "unallocated_budget_usd": (
                f"{max(0.0, remaining):.2f}"
            ),

            "decision_metrics_json": json_cell(
                metrics
            ),

            "creative_recommendations_json": json_cell(
                creative
            ),

            "comparisons_json": json_cell(
                comparisons
            ),

            "evidence_refs_json": json_cell(
                evidence
            ),

            "rationale": rationale

        })

    with OUTPUT.open(
        "w",
        encoding="utf-8",
        newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=OUTPUT_FIELDS,
            lineterminator="\n"
        )

        writer.writeheader()
        writer.writerows(output_rows)

    print(
        f"Generated {OUTPUT} with {len(output_rows)} rows."
    )

    print(
        f"Requests: {len(requests)} | "
        f"Eligible scopes loaded: {len(scopes)} | "
        f"Ads loaded: {len(ads)}"
    )

    if len(output_rows) != len(requests):

        raise SystemExit(
            "ERROR: output row count does not match request count."
        )

    ids = [
        row["case_id"]
        for row in output_rows
    ]

    if len(ids) != len(set(ids)):

        raise SystemExit(
            "ERROR: duplicate case_id in output."
        )

    print(
        "Basic validation passed: "
        "one unique output row per request."
    )


if __name__ == "__main__":
    main()
    