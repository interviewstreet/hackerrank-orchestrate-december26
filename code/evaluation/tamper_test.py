"""Corrupt finished outputs and traces on purpose and count which checker notices.

    python code/evaluation/tamper_test.py <output.csv> <traces dir>

Each fault is applied to one case at a time, to every case where it can be applied.
"""
from __future__ import annotations

import collections
import copy
import csv
import json
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
sys.path.insert(0, str(CODE / "evaluation"))

import audit_traces  # noqa: E402
import checks  # noqa: E402
import independent  # noqa: E402


def _edit(row: dict, column: str, change) -> dict | None:
    value = json.loads(row[column])
    if not value or change(value) is False:
        return None
    return {**row, column: json.dumps(value, ensure_ascii=False)}


def overspend(raw, request, row):
    def change(a):
        a[0]["allocation_usd"] = float(a[0]["allocation_usd"]) + float(request["budget_usd"])
    return _edit(row, "allocations_json", change)


def unallocated(raw, request, row):
    return {**row, "unallocated_budget_usd": str(float(row["unallocated_budget_usd"]) + 5)}


def wrong_ad(raw, request, row):
    def change(a):
        a[0]["ad_variant_id"] = "ad_01" if a[0]["ad_variant_id"] != "ad_01" else "ad_02"
    return _edit(row, "allocations_json", change)


def spend(raw, request, row):
    def change(m):
        if "spend_usd" not in m[0]:
            return False
        m[0]["spend_usd"] += 1
    return _edit(row, "decision_metrics_json", change)


def outcomes(raw, request, row):
    def change(m):
        if m[0].get("qualifying_outcomes") is None:
            return False
        m[0]["qualifying_outcomes"] += 1
    return _edit(row, "decision_metrics_json", change)


def secondary(raw, request, row):
    def change(m):
        if (m[0].get("secondary") or {}).get("value") is None:
            return False
        m[0]["secondary"]["value"] += 0.5
    return _edit(row, "decision_metrics_json", change)


def verdict(raw, request, row):
    def change(m):
        if (m[0].get("secondary") or {}).get("meets_limit") is None:
            return False
        m[0]["secondary"]["meets_limit"] = not m[0]["secondary"]["meets_limit"]
    return _edit(row, "decision_metrics_json", change)


def future_evidence(raw, request, row):
    later = next((k for k, v in raw.dated.items() if v > request["as_of"]), None)
    if later is None:
        return None
    return _edit(row, "evidence_refs_json", lambda e: e.append({"source_id": later, "detail": "injected"}))


ROW_FAULTS = [overspend, unallocated, wrong_ad, spend, outcomes, secondary, verdict, future_evidence]


def _record(trace, change):
    altered = copy.deepcopy(trace)
    step = next((s for s in altered["steps"] if s["step"] == "decision_records"), None)
    if not step or not step["placements"] or change(step["placements"], altered) is False:
        return None
    return altered


TRACE_FAULTS = {
    "a placement record removed": lambda t: _record(t, lambda p, _: p.pop()),
    "an allocation in a record changed": lambda t: _record(
        t, lambda p, _: p[0].update(allocation_usd=p[0]["allocation_usd"] + 1)),
    "outcomes in a record changed": lambda t: _record(
        t, lambda p, _: False if p[0]["performance"]["outcomes"] is None
        else p[0]["performance"].update(outcomes=p[0]["performance"]["outcomes"] + 1)),
    "a reason blanked": lambda t: _record(t, lambda p, _: p[0].update(reason="")),
    "a nonexistent source cited": lambda t: _record(
        t, lambda _, a: next(s for s in a["steps"] if s["step"] == "evidence")["used"]["outcome"].append(
            "outcome-report_999999")),
}


def _ledger(trace, change):
    altered = copy.deepcopy(trace)
    step = next((s for s in altered["steps"] if s["step"] == "constraint_integrity"), None)
    if not step or not step.get("ledger") or change(step["ledger"]) is False:
        return None
    return altered


def _edit_first(entries, wanted, change):
    entry = next((e for e in entries if wanted(e)), None)
    return False if entry is None else change(entry)


TRACE_FAULTS.update({
    "a clause omitted from the ledger": lambda t: _ledger(t, lambda e: e.pop()),
    "a ledger quotation altered": lambda t: _ledger(t, lambda e: e[0].update(text=e[0]["text"] + " ")),
    "an applied threshold weakened": lambda t: _ledger(t, lambda e: _edit_first(
        e, lambda x: x["status"] == "applied" and x.get("value") and ("n" in x["value"] or "pct" in x["value"]),
        lambda x: x["value"].update({k: str(float(v) + 1) for k, v in x["value"].items() if k in ("n", "pct")}))),
    "a normalized figure changed": lambda t: _ledger(t, lambda e: _edit_first(
        e, lambda x: x.get("enforcement") == "enforced" and x.get("source") == "compiler" and x.get("value")
        and ("usd" in x["value"] or "pct" in x["value"]),
        lambda x: x["value"].update({k: float(v) + 1 for k, v in x["value"].items() if k in ("usd", "pct")}))),
    "an unsupported requirement on a paid case": lambda t: _ledger(t, lambda e: e[0].update(enforcement="unsupported")),
    "a clause marked unresolved on a paid case": lambda t: _ledger(t, lambda e: e[0].update(status="unresolved")),
})


def main() -> None:
    csv.field_size_limit(10**8)
    output, folder = Path(sys.argv[1]), Path(sys.argv[2])
    raw, records = independent.Raw(), checks.Records()
    requests = {**independent.requests("marketing_requests.csv")}
    with open(output, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    result = {"outputs": {}, "traces": {}}
    for fault in ROW_FAULTS:
        count = collections.Counter()
        for row in rows:
            request = requests[row["case_id"]]
            bad = fault(raw, request, row)
            if bad is None:
                continue
            count["applied"] += 1
            count["submitted_checker"] += bool(checks.check(records, request, bad))
            count["independent_verifier"] += any(f["kind"] == "violation"
                                                 for f in independent.check_case(raw, request, bad))
        result["outputs"][fault.__name__] = dict(count)
    for name, fault in TRACE_FAULTS.items():
        count = collections.Counter()
        for row in rows:
            trace = json.loads((folder / f"{row['case_id']}.json").read_text(encoding="utf-8"))
            bad = fault(trace)
            if bad is None:
                continue
            count["applied"] += 1
            count["trace_audit"] += bool(audit_traces.audit(raw, requests[row["case_id"]], row, bad))
        result["traces"][name] = dict(count)
    (CODE / "evaluation" / "results" / "tamper.json").write_text(
        json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
