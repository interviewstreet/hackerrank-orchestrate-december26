import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import config
from tools.brief_retriever import BriefRetriever
from tools.evidence_retriever import EvidenceRetriever
from validation.output_validator import validate_case_output


def evaluate_all_cases(
    requests_csv: Path = config.MARKETING_REQUESTS_CSV,
    output_csv: Path = config.OUTPUT_CSV,
    trace_jsonl: Path = config.EVALUATION_DIR / "scored_traces.jsonl",
) -> Dict[str, Any]:
    brief_ret = BriefRetriever()
    ev_ret = EvidenceRetriever()

    with open(requests_csv, "r", encoding="utf-8", newline="") as f:
        requests = list(csv.DictReader(f))
    with open(output_csv, "r", encoding="utf-8", newline="") as f:
        outputs = {r["case_id"]: r for r in csv.DictReader(f)}

    traces = {}
    if trace_jsonl.exists():
        with open(trace_jsonl, "r", encoding="utf-8") as tf:
            for line in tf:
                if line.strip():
                    rec = json.loads(line)
                    traces[rec["case_id"]] = rec

    verdicts: List[Dict[str, Any]] = []
    pass_count = 0
    fail_count = 0

    for req in requests:
        cid = req["case_id"]
        row = outputs.get(cid)
        if row is None:
            fail_count += 1
            verdicts.append({
                "case_id": cid,
                "campaign_id": req["campaign_id"],
                "verdict": "FAIL",
                "reason": "Missing row in output.csv",
            })
            continue

        errs = validate_case_output(ev_ret, req, row)

        # Check brief & evidence refs
        if not brief_ret.get_brief(req["campaign_id"]):
            errs.append(f"Missing campaign brief for {req['campaign_id']}")
        refs = json.loads(row["evidence_refs_json"])
        if not refs:
            errs.append("Empty evidence_refs_json")

        # Check comparison validity
        comps = json.loads(row["comparisons_json"])
        for c in comps:
            if c.get("status") == "analyzed" and not c.get("comparison_id"):
                errs.append("Analyzed comparison missing comparison_id")
            if c.get("status") == "proposed" and c.get("comparison_id") is not None:
                errs.append("Proposed comparison must have null comparison_id")

        if errs:
            fail_count += 1
            verdicts.append({
                "case_id": cid,
                "campaign_id": req["campaign_id"],
                "verdict": "FAIL",
                "reason": "; ".join(errs),
            })
        else:
            pass_count += 1
            allocs = json.loads(row["allocations_json"])
            unalloc = row["unallocated_budget_usd"]
            verdicts.append({
                "case_id": cid,
                "campaign_id": req["campaign_id"],
                "verdict": "PASS",
                "reason": (
                    f"Evidence retrieved within as_of={req['as_of']}; "
                    f"allocated {len(allocs)} eligible passing placement(s), "
                    f"unallocated=${unalloc}; schema, budget, secondary limit, and provenance verified."
                ),
            })

    return {
        "total": len(requests),
        "passed": pass_count,
        "failed": fail_count,
        "verdicts": verdicts,
    }
