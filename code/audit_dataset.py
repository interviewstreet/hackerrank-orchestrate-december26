
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "dataset"

DATABASES = [
    "ads.sqlite",
    "case_scopes.sqlite",
    "delivery_report.sqlite",
    "outcome_reports.sqlite",
    "secondary_reports.sqlite",
    "ad_limits.sqlite",
    "ab_tests.sqlite",
    "video_segment_metrics.sqlite",
]

for database in DATABASES:
    path = DATASET / database

    print("\n" + "=" * 80)
    print(f"DATABASE: {database}")
    print("=" * 80)

    if not path.exists():
        print("FILE NOT FOUND")
        continue

    with sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True) as conn:
        tables = conn.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            ORDER BY name
        """).fetchall()

        for (table,) in tables:
            print(f"\nTABLE: {table}")

            columns = conn.execute(
                f'PRAGMA table_info("{table}")'
            ).fetchall()

            for column in columns:
                print(f"  {column[1]}: {column[2]}")

            count = conn.execute(
                f'SELECT COUNT(*) FROM "{table}"'
            ).fetchone()[0]

            print(f"  ROW COUNT: {count}")

print("\nDATASET AUDIT COMPLETED")
