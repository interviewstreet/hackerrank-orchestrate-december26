"""Compare a sample run with the published worked answers (allocations, metrics, section presence).

    python code/evaluation/compare_samples.py code/runs/sample/output.csv
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return {r["case_id"]: r for r in csv.DictReader(handle)}


def allocation_set(row):
    return sorted((a["ad_variant_id"], a["scope"]["scope_id"], round(float(a["allocation_usd"]), 2))
                  for a in json.loads(row["allocations_json"]))


def metric_map(row):
    out = {}
    for m in json.loads(row["decision_metrics_json"]):
        p, s = m["primary"], m["secondary"]
        out[(m["ad_variant_id"], m["scope"]["scope_id"])] = (
            p["value"], p["status"], s["value"], s["status"], s["meets_limit"])
    return out


def compare(expected, actual):
    tally = {"cases": 0, "allocations": 0, "unallocated": 0, "metric_rows": 0, "metric_rows_matched": 0,
             "analyzed_ids": 0, "proposed_presence": 0, "creative_presence": 0, "budget_fields": 0,
             "budget_fields_matched": 0, "sample_evidence_ids": 0, "sample_evidence_ids_cited": 0}
    differences = []
    for case_id, want in expected.items():
        got = actual[case_id]
        tally["cases"] += 1
        notes = []
        if allocation_set(got) == allocation_set(want):
            tally["allocations"] += 1
        else:
            notes.append("allocations")
        if abs(float(got["unallocated_budget_usd"]) - float(want["unallocated_budget_usd"])) < 0.01:
            tally["unallocated"] += 1
        mine, theirs = metric_map(got), metric_map(want)
        tally["metric_rows"] += len(theirs)
        same = sum(mine.get(k) == v for k, v in theirs.items())
        tally["metric_rows_matched"] += same
        if same != len(theirs):
            notes.append(f"metrics {len(theirs) - same}/{len(theirs)}")
        w, g = json.loads(want["comparisons_json"]), json.loads(got["comparisons_json"])
        for field, status in (("analyzed_ids", "analyzed"), ("proposed_presence", "proposed")):
            a = sorted(str(c.get("comparison_id")) for c in w if c["status"] == status)
            b = sorted(str(c.get("comparison_id")) for c in g if c["status"] == status)
            if a == b:
                tally[field] += 1
            else:
                notes.append(f"{status} {a} vs {b}")
        for c in w:
            if "estimated_cost_usd" in c:
                tally["budget_fields"] += 1
                if any(all(d.get(k) == c.get(k) for k in ("estimated_cost_usd", "available_for_test_usd", "fits_budget"))
                       for d in g):
                    tally["budget_fields_matched"] += 1
                else:
                    notes.append("test budget fields")
        have, wants = bool(json.loads(got["creative_recommendations_json"])), bool(
            json.loads(want["creative_recommendations_json"]))
        if have == wants:
            tally["creative_presence"] += 1
        else:
            notes.append(f"creative expected={wants} got={have}")
        cited = {e["source_id"] for e in json.loads(got["evidence_refs_json"])}
        ids = [e["source_id"] for e in json.loads(want["evidence_refs_json"])]
        tally["sample_evidence_ids"] += len(ids)
        tally["sample_evidence_ids_cited"] += sum(i in cited for i in ids)
        if notes:
            differences.append((case_id, notes))
    return tally, differences


if __name__ == "__main__":
    tally, differences = compare(load(ROOT / "dataset" / "sample_output.csv"), load(sys.argv[1]))
    print(json.dumps(tally, indent=1))
    for case_id, notes in differences:
        print(case_id, "; ".join(notes))
