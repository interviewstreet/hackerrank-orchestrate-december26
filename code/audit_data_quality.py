
from pathlib import Path
import sqlite3
from collections import Counter, defaultdict

DATASET = Path("dataset")


def connect(db_name):
    return sqlite3.connect(
        f"file:{(DATASET / db_name).resolve().as_posix()}?mode=ro",
        uri=True
    )


def read_all(db_name, query):
    with connect(db_name) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(query).fetchall()]


def audit_references(label, child_rows, child_key, parent_rows, parent_key):
    parent_ids = {row[parent_key] for row in parent_rows}
    missing = [
        row[child_key]
        for row in child_rows
        if row[child_key] not in parent_ids
    ]

    print(f"\n{label}")
    print(f"  Child records: {len(child_rows)}")
    print(f"  Missing parent references: {len(missing)}")
    if missing:
        print(f"  Examples: {missing[:10]}")


def audit_duplicates(label, rows, keys):
    counts = Counter(
        tuple(row.get(key) for key in keys)
        for row in rows
    )
    duplicates = [
        (key, count)
        for key, count in counts.items()
        if count > 1
    ]

    print(f"\n{label}")
    print(f"  Duplicate groups: {len(duplicates)}")
    for item in duplicates[:10]:
        print(f"  {item}")


def main():
    print("========== FULL DATA QUALITY AUDIT ==========")

    ads = read_all("ads.sqlite", "SELECT * FROM ads")
    scopes = read_all("case_scopes.sqlite", "SELECT * FROM case_scopes")
    deliveries = read_all(
        "delivery_report.sqlite", "SELECT * FROM delivery_report"
    )
    outcomes = read_all(
        "outcome_reports.sqlite", "SELECT * FROM outcome_reports"
    )
    secondary = read_all(
        "secondary_reports.sqlite", "SELECT * FROM secondary_reports"
    )
    limits = read_all("ad_limits.sqlite", "SELECT * FROM ad_limits")
    tests = read_all("ab_tests.sqlite", "SELECT * FROM ab_tests")
    segments = read_all(
        "video_segment_metrics.sqlite",
        "SELECT * FROM video_segment_metrics"
    )

    audit_references(
        "Delivery -> Scope",
        deliveries, "scope_id", scopes, "scope_id"
    )
    audit_references(
        "Delivery -> Ad",
        deliveries, "ad_id", ads, "ad_id"
    )
    audit_references(
        "Outcome -> Delivery",
        outcomes, "delivery_id", deliveries, "delivery_id"
    )
    audit_references(
        "Secondary -> Delivery",
        secondary, "delivery_id", deliveries, "delivery_id"
    )
    audit_references(
        "A/B Test -> Delivery",
        tests, "delivery_id", deliveries, "delivery_id"
    )
    audit_references(
        "Video Segment -> Delivery",
        segments, "delivery_id", deliveries, "delivery_id"
    )
    audit_references(
        "Ad Limit -> Scope",
        limits, "scope_id", scopes, "scope_id"
    )
    audit_references(
        "Ad Limit -> Ad",
        limits, "ad_id", ads, "ad_id"
    )

    audit_duplicates(
        "Duplicate ad IDs", ads, ["ad_id"]
    )
    audit_duplicates(
        "Duplicate scope IDs", scopes, ["scope_id"]
    )
    audit_duplicates(
        "Duplicate delivery IDs", deliveries, ["delivery_id"]
    )

    audit_duplicates(
        "Duplicate outcome report IDs", outcomes, ["report_id"]
    )
    audit_duplicates(
        "Duplicate secondary report IDs", secondary, ["report_id"]
    )

    audit_duplicates(
        "Potential duplicate secondary metrics",
        secondary,
        ["delivery_id", "metric", "window_days", "reported_on"]
    )

    print("\n========== ELIGIBILITY SUMMARY ==========")
    print(Counter(row["eligible"] for row in scopes))

    print("\n========== A/B TEST ARM SUMMARY ==========")
    arms = defaultdict(set)
    for row in tests:
        arms[row["comparison_id"]].add(row["arm_id"])

    print(f"Comparisons: {len(arms)}")
    print("Arm-count distribution:", Counter(len(v) for v in arms.values()))

    print("\n========== REPORTING DATE SUMMARY ==========")
    for name, rows in [
        ("Delivery", deliveries),
        ("Outcome", outcomes),
        ("Secondary", secondary),
        ("Limits", limits),
        ("A/B Tests", tests),
        ("Video Segments", segments),
    ]:
        date_keys = [
            key for key in ("delivery_date", "reported_on", "settles_on")
            if rows and key in rows[0]
        ]
        for key in date_keys:
            values = [r[key] for r in rows if r.get(key)]
            print(
                f"{name}.{key}: "
                f"{min(values) if values else 'N/A'} -> "
                f"{max(values) if values else 'N/A'}"
            )

    print("\n========== AUDIT COMPLETED ==========")


if __name__ == "__main__":
    main()
