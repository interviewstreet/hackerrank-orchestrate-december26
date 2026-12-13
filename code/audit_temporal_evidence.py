
from pathlib import Path
from datetime import date
import csv
import sqlite3
from collections import Counter

DATASET = Path("dataset")


def load_db(db_name, table):
    path = (DATASET / db_name).resolve().as_posix()
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(
            f"SELECT * FROM {table}"
        )]


def parse_date(value):
    return date.fromisoformat(value) if value else None


def count_dates(rows, field, cutoff):
    available = 0
    future = 0
    missing = 0

    for row in rows:
        value = parse_date(row.get(field))
        if value is None:
            missing += 1
        elif value <= cutoff:
            available += 1
        else:
            future += 1

    return available, future, missing


def main():
    with open(DATASET / "marketing_requests.csv",
              newline="", encoding="utf-8-sig") as file:
        requests = list(csv.DictReader(file))

    scopes = load_db("case_scopes.sqlite", "case_scopes")
    deliveries = load_db("delivery_report.sqlite", "delivery_report")
    outcomes = load_db("outcome_reports.sqlite", "outcome_reports")
    secondary = load_db("secondary_reports.sqlite", "secondary_reports")
    limits = load_db("ad_limits.sqlite", "ad_limits")
    tests = load_db("ab_tests.sqlite", "ab_tests")
    segments = load_db(
        "video_segment_metrics.sqlite", "video_segment_metrics"
    )

    scope_by_id = {r["scope_id"]: r for r in scopes}
    delivery_by_id = {r["delivery_id"]: r for r in deliveries}

    summaries = Counter()
    cutoff_dates = []

    for request in requests:
        case_id = request["case_id"]
        cutoff = parse_date(request["as_of"])
        cutoff_dates.append(cutoff)

        case_scopes = [
            s for s in scopes if s["case_id"] == case_id
        ]
        scope_ids = {s["scope_id"] for s in case_scopes}

        case_deliveries = [
            d for d in deliveries if d["scope_id"] in scope_ids
        ]
        delivery_ids = {d["delivery_id"] for d in case_deliveries}

        case_outcomes = [
            r for r in outcomes if r["delivery_id"] in delivery_ids
        ]
        case_secondary = [
            r for r in secondary if r["delivery_id"] in delivery_ids
        ]
        case_limits = [
            r for r in limits if r["scope_id"] in scope_ids
        ]
        case_tests = [
            r for r in tests if r["delivery_id"] in delivery_ids
        ]
        case_segments = [
            r for r in segments if r["delivery_id"] in delivery_ids
        ]

        sources = {
            "delivery_date": (case_deliveries, "delivery_date"),
            "outcome_reported": (case_outcomes, "reported_on"),
            "outcome_settles": (case_outcomes, "settles_on"),
            "secondary_reported": (case_secondary, "reported_on"),
            "secondary_settles": (case_secondary, "settles_on"),
            "limit_reported": (case_limits, "reported_on"),
            "limit_effective": (case_limits, "effective_on"),
            "ab_test_reported": (case_tests, "reported_on"),
            "video_segment_reported": (case_segments, "reported_on"),
        }

        for name, (rows, field) in sources.items():
            available, future, missing = count_dates(
                rows, field, cutoff
            )
            summaries[(name, "available")] += available
            summaries[(name, "future")] += future
            summaries[(name, "missing")] += missing

        if not case_scopes:
            summaries[("case", "missing_scopes")] += 1

        if not case_deliveries:
            summaries[("case", "no_deliveries")] += 1

        if any(s["eligible"] is None for s in case_scopes):
            summaries[("case", "unknown_eligibility")] += 1

    print("========== REQUEST SUMMARY ==========")
    print(f"Requests: {len(requests)}")
    print(f"Unique case IDs: {len(set(r['case_id'] for r in requests))}")
    print(f"Cutoff range: {min(cutoff_dates)} -> {max(cutoff_dates)}")

    print("\n========== TEMPORAL EVIDENCE ==========")
    for source in [
        "delivery_date",
        "outcome_reported",
        "outcome_settles",
        "secondary_reported",
        "secondary_settles",
        "limit_reported",
        "limit_effective",
        "ab_test_reported",
        "video_segment_reported",
    ]:
        print(f"\n{source}")
        for status in ("available", "future", "missing"):
            print(f"  {status}: {summaries[(source, status)]}")

    print("\n========== CASE COVERAGE ==========")
    for key in (
        "missing_scopes",
        "no_deliveries",
        "unknown_eligibility",
    ):
        print(f"{key}: {summaries[('case', key)]}")

    print("\n========== AUDIT COMPLETED ==========")


if __name__ == "__main__":
    main()
