#!/usr/bin/env python3
"""Run the agent. --sample scores against the 37 worked plans."""
import argparse,os
import csv
import json
from pathlib import Path

from agent import data, llm
from agent.run import COLUMNS, plan_case


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def key(row):
    return sorted((a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"]))
                  for a in json.loads(row["allocations_json"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true")
    ap.add_argument('--live',action='store_true')
    ap.add_argument('--env',default=None)
    ap.add_argument('--replay',action='store_true')
    args = ap.parse_args()
    if not (args.live or args.replay):os.environ['CAMPAIGN_MODEL']='0'
    if args.live or args.replay:
        llm.configure(args.env)
        if not llm.enabled():raise SystemExit('Incomplete model configuration')
        if args.replay:
            os.environ['CAMPAIGN_REPLAY']='1'
    name = "sample_marketing_requests.csv" if args.sample else "marketing_requests.csv"
    out = data.ROOT / ("sample_predictions.csv" if args.sample else "output.csv")
    traces = Path(__file__).parent / ("traces_sample.jsonl" if args.sample else "traces.jsonl")
    if llm.enabled():
        llm.USAGE.update(model=os.environ['LLM_MODEL'],provider='Google' if os.environ['LLM_BASE_URL'].startswith('https://generativelanguage.googleapis.com/') else 'OpenAI compatible')
    rows = []
    staging=traces.with_suffix('.tmp')
    with open(staging, "w", encoding="utf-8") as tf:
        from concurrent.futures import ThreadPoolExecutor
        cases=read(data.DATA / name)
        with ThreadPoolExecutor(max_workers=1) as pool:
            results=list(pool.map(plan_case,cases))
        for row,trace in results:
            rows.append(row)
            tf.write(json.dumps(trace) + "\n")
    staging.replace(traces)
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS,lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    held = sum(r["allocations_json"] == "[]" for r in rows)
    print(f"{len(rows)} plans -> {out.name}; {held} hold everything; LLM usage {llm.USAGE}")
    if args.sample:
        gold = {r["case_id"]: r for r in read(data.DATA / "sample_output.csv")}
        wrong = [r["case_id"] for r in rows if key(r) != key(gold[r["case_id"]])]
        print(f"allocation exact match: {len(rows) - len(wrong)}/{len(rows)}; mismatches: {wrong}")
    else:
        (Path(__file__).parent / "usage.json").write_text(json.dumps(llm.USAGE | {"requests": len(rows)}))


if __name__ == "__main__":
    main()
