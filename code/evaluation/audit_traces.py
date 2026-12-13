"""Check each trace and its placement records against the request, the raw data and the output row.

    python code/evaluation/audit_traces.py <output.csv> <traces dir>

Imports nothing from the agent. It asks whether the account of a decision is complete and true, which is a different
question from whether the decision is right (independent.py).
"""
from __future__ import annotations

import collections
import copy
import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import independent  # noqa: E402

CENT = 0.011
KINDS = {"mandatory", "preference", "objective", "context", "unresolved"}


def _figures(text: str) -> list[float]:
    return [float(x.replace(",", "")) for x in re.findall(r"\$\s?(\d[\d,]*(?:\.\d+)?)|(\d+(?:\.\d+)?)\s?(?:%|percent)",
                                                           text) for x in x if x]


def ledger_problems(request: dict, record: dict, abstained: bool) -> list[str]:
    """Is every word of the request accounted for, truthfully, and does anything open stop the case?"""
    question, problems = request["question"], []
    entries = record.get("ledger")
    if entries is None:
        return [] if record.get("status") == "failed" else ["no coverage ledger"]
    covered = [False] * len(question)
    for entry in entries:
        a, b = entry["span"]
        if question[a:b] != entry["text"]:
            problems.append("a ledger entry does not quote the request")
        if entry["kind"] not in KINDS:
            problems.append(f"unknown ledger kind: {entry['kind']}")
        covered[a:b] = [True] * (b - a)
        value = entry.get("value") or {}
        if entry["status"] == "restated" and "value" in value:
            field = "budget_usd" if entry["requirement"] == "budget" else "secondary_limit_pct"
            if float(value["value"]) != float(request[field]) or (
                    entry["requirement"] == "limit" and value["operator"] != request["secondary_operator"]):
                problems.append("a restatement is normalized to a different value or direction")
        if entry.get("enforcement") in ("unsupported", "needs_clarification", "conflicting") and not abstained:
            problems.append("an unenforced requirement did not stop the case")
        if entry.get("source") == "compiler" and entry.get("enforcement") == "enforced":
            for key, field in (("usd", "budget_usd"), ("pct", "secondary_limit_pct")):
                if key in value and float(value[key]) != float(request[field]):
                    problems.append("a figure is normalized to something other than the request field")
        if entry["status"] == "applied":
            for key in ("n", "pct"):
                if key in value and float(value[key]) not in [float(x) for x in re.findall(r"\d+(?:\.\d+)?", entry["text"])]:
                    problems.append("an applied rule's value is not the one its text states")
        if entry["status"] in ("unresolved", "conflicting") and not abstained:
            problems.append("an open requirement did not stop the case")
        if entry["status"] in ("restated",) and entry["source"] == "model":
            stated = _figures(entry["text"])
            if stated and not set(stated) <= {float(request["budget_usd"]), float(request["secondary_limit_pct"])}:
                problems.append("a model reading accepted a figure that matches no field")
    lost = "".join(c if not seen else " " for c, seen in zip(question, covered))
    if re.search(r"[^\W_]", lost):
        problems.append(f"words missing from the ledger: {lost.split()[:4]}")
    if record.get("status") != "complete" and not abstained:
        problems.append("an incomplete reading was not stopped")
    return problems


def audit(raw: independent.Raw, request: dict, row: dict, trace: dict) -> list[str]:
    problems: list[str] = []
    steps = {}
    for step in trace.get("steps", []):
        steps.setdefault(step["step"], step)
    missing = [s for s in ("request", "constraint_integrity", "execution_path") if s not in steps]
    if missing:
        return [f"missing step: {', '.join(missing)}"]
    question, as_of = request["question"], request["as_of"]
    text = json.dumps(steps["request"], ensure_ascii=False)
    if json.dumps(question, ensure_ascii=False)[1:-1] not in text or as_of not in text:
        problems.append("request text or cutoff differs from the dataset")
    problems += ledger_problems(request, steps["constraint_integrity"], bool(trace.get("abstained")))
    for item in steps["constraint_integrity"].get("constraints", []):
        a, b = item["span"]
        if question[a:b] != item["text"]:
            problems.append("a constraint span does not quote the request")
    if trace.get("abstained"):
        if json.loads(row["allocations_json"]):
            problems.append("abstained but money was allocated")
        return problems
    if "evidence" not in steps or "decision_records" not in steps:
        return problems + ["missing evidence or decision records"]

    used = [i for ids in steps["evidence"]["used"].values() for i in ids]
    for source in used:
        if source not in raw.dated:
            problems.append(f"cites a row that does not exist: {source}")
        elif raw.dated[source] > as_of:
            problems.append(f"used a row dated after the cutoff: {source}")
    rules, _ = independent.obligations(request)
    # Ineligible markets need records too, so read every scope of the case as if it were open.
    everywhere = copy.copy(raw)
    everywhere.scopes = {request["case_id"]: [{**s, "eligible": 1} for s in raw.scopes[request["case_id"]]]}
    expected = independent.placements(everywhere, request, rules)
    records = steps["decision_records"]["placements"]
    keys = [(r["ad_id"], r["scope_id"]) for r in records]
    if len(keys) != len(set(keys)):
        problems.append("two records for one placement")
    for key in set(expected) - set(keys):
        problems.append(f"no record for {key[0]} in {key[1]}")
    paid = {(a["ad_variant_id"], a["scope"]["scope_id"]): float(a["allocation_usd"])
            for a in json.loads(row["allocations_json"])}
    for key in set(paid) - set(keys):
        problems.append(f"funded placement has no record: {key[0]} in {key[1]}")
    for record in records:
        key = (record["ad_id"], record["scope_id"])
        usd = paid.get(key, 0.0)
        if abs(record["allocation_usd"] - usd) > CENT or (record["status"] == "funded") != bool(usd):
            problems.append(f"record disagrees with the output: {key[0]} in {key[1]}")
        if not record.get("reason"):
            problems.append(f"no reason: {key[0]}")
        if record["status"] == "funded" and not all(c["passed"] for c in record["eligibility"]):
            failed = [c["check"] for c in record["eligibility"] if not c["passed"]]
            problems.append(f"funded despite failing {failed}: {key[0]}")
        true = expected.get(key)
        if true:
            stated = record["performance"]
            if abs(stated["spend_usd"] - true["spend"]) > CENT or stated["outcomes"] != true["outcomes"]:
                problems.append(f"performance differs from the raw reports: {key[0]} in {key[1]}")
            if stated["secondary_pct"] is not None and true["rate"] is not None \
                    and abs(stated["secondary_pct"] - true["rate"]) > 0.0051:
                problems.append(f"secondary rate differs from the raw reports: {key[0]} in {key[1]}")
        for source in record["evidence_refs"]:
            if raw.dated.get(source, "") > as_of:
                problems.append(f"record cites a row dated after the cutoff: {source}")
    recommended = json.loads(row["creative_recommendations_json"])
    described = steps.get("creative_records", {}).get("records", [])
    if [r["proposed_change"] for r in recommended] != [d["modification"] for d in described]:
        problems.append("creative records do not match the recommendations")
    return problems


def run(output: Path, traces: Path) -> dict:
    csv.field_size_limit(10**8)
    raw = independent.Raw()
    requests = {**independent.requests("marketing_requests.csv"),
                **independent.requests("sample_marketing_requests.csv")}
    cases, kinds, records = {}, collections.Counter(), 0
    with open(output, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        trace = json.loads((traces / f"{row['case_id']}.json").read_text(encoding="utf-8"))
        found = audit(raw, requests[row["case_id"]], row, trace)
        records += sum(len(s["placements"]) for s in trace["steps"] if s["step"] == "decision_records")
        if found:
            cases[row["case_id"]] = found
            kinds.update(f.split(":")[0] for f in found)
    return {"cases": len(rows), "placement_records": records, "cases_with_problems": len(cases),
            "problems": dict(kinds.most_common()), "detail": cases}


if __name__ == "__main__":
    result = run(Path(sys.argv[1]), Path(sys.argv[2]))
    (Path(__file__).parent / "results" / "trace_audit.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in result.items() if k != "detail"}, indent=1))
    for case, found in list(result["detail"].items())[:8]:
        print(case, found[:3])
