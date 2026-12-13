
from pathlib import Path
import sqlite3
import csv
from collections import Counter, defaultdict

DATASET = Path("dataset")


def read_db(filename, query):
    path = (DATASET / filename).resolve().as_posix()
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(query)]


def show_distribution(title, rows, field):
    print(f"\n========== {title} ==========")
    counts = Counter(
        str(row.get(field)) if row.get(field) is not None else "<NULL>"
        for row in rows
    )
    for value, count in counts.most_common():
        print(f"{value}: {count}")


def main():
    outcomes = read_db(
        "outcome_reports.sqlite",
        "SELECT * FROM outcome_reports"
    )
    secondary = read_db(
        "secondary_reports.sqlite",
        "SELECT * FROM secondary_reports"
    )
    limits = read_db(
        "ad_limits.sqlite",
        "SELECT * FROM ad_limits"
    )
    requests = read_db(
        "case_scopes.sqlite",
        "SELECT * FROM case_scopes"
    )

    show_distribution("OUTCOME EVENTS", outcomes, "event")
    show_distribution("OUTCOME STAGES", outcomes, "stage")
    show_distribution(
        "OUTCOME SETTLEMENT DATE PRESENCE",
        outcomes,
        "settles_on"
    )

    show_distribution("SECONDARY METRICS", secondary, "metric")
    show_distribution(
        "SECONDARY WINDOW DAYS",
        secondary,
        "window_days"
    )
    show_distribution(
        "SECONDARY SETTLEMENT DATE PRESENCE",
        secondary,
        "settles_on"
    )

    show_distribution("AD LIMIT REASONS", limits, "reason")

    print("\n========== SECONDARY METRIC EXAMPLES ==========")
    for metric in sorted({
        row["metric"] for row in secondary
        if row["metric"] is not None
    }):
        examples = [
            row for row in secondary if row["metric"] == metric
        ]
        print(f"\nMetric: {metric} | Records: {len(examples)}")
        for row in examples[:3]:
            print(row)

    print("\n========== OUTCOME EXAMPLES WITH NULL SETTLEMENT ==========")
    null_settles = [
        row for row in outcomes if row["settles_on"] is None
    ]
    for row in null_settles[:8]:
        print(row)

    print("\n========== OUTCOME EXAMPLES WITH SETTLEMENT DATE ==========")
    settled = [
        row for row in outcomes if row["settles_on"] is not None
    ]
    for row in settled[:8]:
        print(row)

    print("\n========== SCOPE COVERAGE RECONCILIATION ==========")
    with open(
        DATASET / "marketing_requests.csv",
        newline="",
        encoding="utf-8-sig"
    ) as file:
        case_ids = {
            row["case_id"] for row in csv.DictReader(file)
        }

    scope_case_ids = {row["case_id"] for row in requests}
    print("Request cases:", len(case_ids))
    print("Scope cases:", len(scope_case_ids))
    print("Scope cases without request:", len(scope_case_ids - case_ids))
    print("Request cases without scope:", len(case_ids - scope_case_ids))

    print("\n========== AUDIT COMPLETED ==========")


if __name__ == "__main__":
    main()
