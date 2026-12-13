#!/usr/bin/env python3
"""Evaluate evidence, reasoning and decision for every plan.

Re-reads the raw databases instead of trusting the planner's own numbers.
"""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
from agent import data, llm  # noqa: E402  (raw retrieval only, no planner)
from agent.run import COLUMNS  # noqa: E402


def check(case,row,trace):
    try:
        if list(row)!=COLUMNS:raise ValueError("wrong fields")
        for k,v in row.items():
            if k.endswith('_json'):
                arr=json.loads(v)
                if not isinstance(arr,list) or not all(isinstance(item,dict) for item in arr):raise ValueError("invalid "+k)
        import math
        if not math.isfinite(float(row['unallocated_budget_usd'])):raise ValueError("nonfinite reserve")
        return inspect_case(case,row,trace)
    except (OSError,OverflowError,KeyError,TypeError,AttributeError,IndexError,ValueError,ZeroDivisionError) as exc:
        return ['malformed evidence or row '+str(exc)],[],'Input validation failed.'

def inspect_case(case, row, trace):
    fails, review = [], []
    as_of, budget = case["as_of"], float(case["budget_usd"])
    scopes = {s["scope_id"]: s for s in data.scopes(case["case_id"])}
    allocs = json.loads(row["allocations_json"])
    refs = [r["source_id"] for r in json.loads(row["evidence_refs_json"])]

    # Evidence: every cited record exists, belongs to this case and predates the cutoff.
    deliveries = {d["delivery_id"]: d for s in scopes for d in data.index("delivery_report", "scope_id").get(s, [])}
    from agent.context import reference
    external=reference(case)
    if external:deliveries[external[0]['delivery_id']]=external[0]
    for name, key in (("outcome_reports", "report_id"), ("secondary_reports", "report_id"),
                      ("video_segment_metrics", "segment_report_id")):
        rows = data.index(name, key)
        for ref in refs:
            for r in rows.get(ref, []):
                if r["delivery_id"] not in deliveries:
                    fails.append(f"evidence: {ref} is from another case")
                if r["reported_on"] > as_of:
                    fails.append(f"evidence: {ref} published after cutoff")

    # Decision: budget, eligibility, caps, secondary limit.
    total = sum(a["allocation_usd"] for a in allocs)
    if abs(total + float(row["unallocated_budget_usd"]) - budget) > 0.01:
        fails.append("decision: budget does not reconcile")
    per_scope = Counter()
    for a in allocs:
        sid, ad_id, amount = a["scope"]["scope_id"], a["ad_variant_id"], a["allocation_usd"]
        scope = scopes.get(sid)
        if not scope or scope["eligible"] != 1:
            fails.append(f"decision: {sid} is not an eligible scope of this case")
            continue
        per_scope[sid] += amount
        limit = data.ad_limit(sid, ad_id, as_of)
        if limit and amount > limit["max_spend_usd"] + 0.01:
            fails.append(f"decision: {ad_id} exceeds its ad limit")
        num = den = 0
        for d in data.index("delivery_report", "scope_id").get(sid, []):
            if d["ad_id"] != ad_id or d["delivery_date"] > as_of:
                continue
            _, sec = data.delivery_evidence(d, case["success_event"], case["secondary_metric"], as_of)
            if sec:
                num, den = num + sec["numerator"], den + sec["denominator"]
        limit_pct = float(case["secondary_limit_pct"])
        value = 100 * num / den if den else None
        ok = value is not None and (value <= limit_pct + 1e-9 if case["secondary_operator"] == "<="
                                    else value >= limit_pct - 1e-9)
        if not ok and 'worst-case' in case['question']:
            import re
            bounds=re.search(r'fixed (\d+)-checkout cohort: (\d+) have been adjudicated.*?records (\d+) misroutes',case['question'])
            if bounds and den==0:
                total_audit,known,bad=map(int,bounds.groups())
                ok=total_audit>0 and bad+total_audit-known<=total_audit*limit_pct/100
        if not ok:
            fails.append(f"decision: {ad_id} in {sid} does not pass the secondary limit")
    for sid, amount in per_scope.items():
        if amount > (scopes[sid]["max_spend_usd"] if scopes[sid]["max_spend_usd"] is not None else budget) + 0.01:
            fails.append(f"decision: {sid} exceeds its cap")

    # Reasoning: things rules cannot settle are flagged, not passed silently.
    terms = trace["terms"]
    comps = json.loads(row["comparisons_json"])
    if terms["creative_requirement"] and not terms.get("model_reviewed"):
        review.append("visual approval condition not checked")
    from verify import validate
    try:validate(case,row,trace,review)
    except (OSError,OverflowError,TypeError,IndexError,KeyError,ValueError,ZeroDivisionError) as exc:fails.append("independent audit "+str(exc))
    if not row["rationale"].strip():
        fails.append("reasoning: empty rationale")
    from audit import audit
    detail=audit(case,row,trace,fails,review)
    return fails, review, detail


def main():
    def read(p):
        with open(p, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    cases = read(data.DATA / "marketing_requests.csv")
    rows = read(data.ROOT / "output.csv")
    assert len(cases)==len(rows)==len(set(r["case_id"] for r in rows))==500
    assert list(rows[0]) == COLUMNS, "wrong output schema"
    assert [r["case_id"] for r in rows] == [c["case_id"] for c in cases], "case coverage mismatch"
    with open(CODE / "traces.jsonl", encoding="utf-8") as f:
        raw=list(map(json.loads,f))
        assert [t["case_id"] for t in raw]==[r["case_id"] for r in rows]
        traces = {t["case_id"]: t for t in raw}
    results = []
    for case, row in zip(cases, rows):
        fails, review, detail = check(case, row, traces[case["case_id"]])
        if not fails:
            from optimality import value_check
            try:
                result=value_check(case,traces[case["case_id"]])
                detail+=' '+result+'.'
                if result.startswith('review'):review.append('objective discrepancy')
            except (ValueError,TypeError,IndexError,KeyError,ArithmeticError,OSError,StopIteration):
                review.append('objective check unavailable')
        verdict = "FAIL"  if fails else "NEEDS_REVIEW" if review else "PASS"
        results.append((case["case_id"], verdict, detail+" "+"; ".join(fails + review)))
    count = Counter(v for _, v, _ in results)
    lines = ["# Evaluation", "",
             f"Cases: {len(results)}. " + ", ".join(f"{k}: {v}" for k, v in sorted(count.items())), "",
             "PASS means the rule checks passed; it is not a review of free-text interpretation by a model.",
             "NEEDS_REVIEW flags visual or causal uncertainty or missing references.",
             "", "| case_id | verdict | notes |", "|---|---|---|"]
    lines += [f"| {c} | {v} | {n} |" for c, v, n in results]
    # The supplementary review applies only to the archived run.
    import hashlib
    memo=CODE/'evaluation'/'review.md'
    if memo.exists() and hashlib.sha256((data.ROOT/'output.csv').read_bytes()).hexdigest()==(memo.with_suffix('.sha256')).read_text().strip():
        lines.extend(['',memo.read_text(encoding='utf8').strip()])
    (CODE / "evaluation" / "evaluation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    u = json.loads((CODE / "usage.json").read_text())
    from usage import render
    (CODE/'evaluation'/'usage_report.md').write_text(render(u,traces),encoding='utf-8')
    print(dict(count))
    for r in [r for r in results if r[1] == "FAIL"][:10]:
        print(r)


    if count["FAIL"]:raise SystemExit(1)

if __name__ == "__main__":
    main()
