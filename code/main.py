"""Run the campaign agent.

    python code/main.py                      # all scored requests -> output.csv
    python code/main.py --sample             # the worked samples -> code/runs/sample/output.csv
    python code/main.py --cases case_50,case_91 --name subset
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent import config  # noqa: E402
from agent.data import Store, read_requests  # noqa: E402
from agent.llm import LLM  # noqa: E402
from agent.pipeline import code_version, load_checkpoint, run_case  # noqa: E402
from agent.compose import COLUMNS  # noqa: E402
from evaluation import analysis  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sample", action="store_true", help="run the worked sample requests")
    parser.add_argument("--cases", help="comma-separated case IDs or a file with one per line")
    parser.add_argument("--name", help="name for a partial run (output goes to code/runs/<name>/)")
    parser.add_argument("--no-llm", action="store_true", help="use cached model replies only")
    parser.add_argument("--upgrade-gates", action="store_true",
                        help="redo clearance checks that only a lite model has answered, when strong quota is back")
    parser.add_argument("--candidate", action="store_true",
                        help="full run into code/runs/candidate/, leaving output.csv and code/traces untouched")
    parser.add_argument("--force", action="store_true", help="ignore checkpoints")
    args = parser.parse_args()

    requests = read_requests("sample_marketing_requests.csv" if args.sample else "marketing_requests.csv")
    name = args.name or ("sample" if args.sample else "candidate" if args.candidate else None)
    if args.cases:
        text = Path(args.cases).read_text(encoding="utf-8") if Path(args.cases).is_file() else args.cases
        wanted = {c for c in text.replace(",", " ").split()}
        requests = [r for r in requests if r["case_id"] in wanted]
        name = name or "subset"
        missing = wanted - {r["case_id"] for r in requests}
        if missing:
            parser.error(f"unknown case IDs: {', '.join(sorted(missing))}")
    # Partial runs never overwrite the submission file at the repository root.
    target = config.CODE_DIR / "runs" / name / "output.csv" if name else config.REPO_ROOT / "output.csv"

    if name:  # partial and candidate runs keep their traces away from the submitted ones
        config.TRACE_DIR = config.CODE_DIR / "runs" / name / "traces"
    store, llm, version = Store(), LLM(enabled=not args.no_llm, upgrade=args.upgrade_gates), code_version()
    config.TRACE_DIR.mkdir(parents=True, exist_ok=True)
    rows, incomplete, failed = [], [], []
    def process(request):
        """One case: its checkpoint, or a fresh run written atomically."""
        trace = None if args.force else load_checkpoint(request, version)
        if trace and args.upgrade_gates and any(c["purpose"] == "gate" and "lite" in c["model"] for c in trace["model_calls"]):
            trace = None
        if trace is None:
            try:
                _, trace = run_case(store, llm, request)
            except Exception as err:  # one bad case must not stop the run; rerunning retries it
                return request, None, err
            path = config.TRACE_DIR / f"{request['case_id']}.json"
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(trace, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
            os.replace(temporary, path)
        return request, trace, None

    pool = ThreadPoolExecutor(max_workers=max(1, config.WORKERS))
    # map yields in request order whatever order the cases finish in.
    for index, (request, trace, error) in enumerate(pool.map(process, requests), 1):
        if error:
            print(f"  {request['case_id']}: failed with {type(error).__name__}: {error}", file=sys.stderr)
            failed.append(request["case_id"])
            continue
        rows.append(trace["output"])
        if not trace["complete"]:
            incomplete.append(request["case_id"])
            print(f"  {request['case_id']}: {'; '.join(trace['errors'])[:200]}", file=sys.stderr)
        if index % 50 == 0 or index == len(requests):
            print(f"{index}/{len(requests)} done, model spend at list price ${llm.spent:.4f}", flush=True)

    if failed:
        print(f"{len(failed)} cases failed and no output was written; run the command again to retry them",
              file=sys.stderr)
        return 1
    if llm.errors:
        print("model errors: " + ", ".join(f"{e} x{n}" for e, n in Counter(llm.errors).items()), file=sys.stderr)
    if incomplete and not name:
        print(f"{len(incomplete)} cases are incomplete, so {target} was not overwritten", file=sys.stderr)
        return 2
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {target} ({len(rows)} rows, {len(incomplete)} incomplete)")
    if not args.sample:  # certificates, sensitivity, uncertainty and provenance from the decisions just written
        analysis.write(target, config.TRACE_DIR, target.parent if name else config.CODE_DIR / "evaluation")
    return 2 if incomplete else 0


if __name__ == "__main__":
    raise SystemExit(main())
