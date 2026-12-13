
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "dataset"

def inspect_database(db_name, query, params=()):
    path = DATASET / db_name

    with sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, params).fetchall()

        print(f"\n===== {db_name} =====")
        for row in rows[:8]:
            print(dict(row))

# Inspect campaign briefs
brief_dir = DATASET / "campaign_briefs"

print("\n===== CAMPAIGN BRIEFS =====")
for path in sorted(brief_dir.glob("*"))[:5]:
    print(f"\nFILE: {path.name}")
    print(path.read_text(encoding="utf-8")[:2500])

# Inspect ad catalog
inspect_database(
    "ads.sqlite",
    "SELECT * FROM ads LIMIT 5"
)

# Inspect scopes
inspect_database(
    "case_scopes.sqlite",
    "SELECT * FROM case_scopes LIMIT 5"
)

# Inspect delivery records
inspect_database(
    "delivery_report.sqlite",
    "SELECT * FROM delivery_report LIMIT 5"
)

# Inspect outcome reports
inspect_database(
    "outcome_reports.sqlite",
    "SELECT * FROM outcome_reports LIMIT 5"
)

# Inspect A/B tests
inspect_database(
    "ab_tests.sqlite",
    "SELECT * FROM ab_tests LIMIT 5"
)

print("\nRELATIONSHIP AUDIT COMPLETED")
