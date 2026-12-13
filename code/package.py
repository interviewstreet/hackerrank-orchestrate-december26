"""Build code.zip from the solution files, both reports and the traces of the scored cases.

    python code/package.py

Refuses to package unless output.csv covers every scored request with a complete trace.
"""
import csv
import json
import re
import sys
import zipfile
from pathlib import Path

CODE = Path(__file__).resolve().parent
ROOT = CODE.parent
# Caches, run outputs and traces are not solution files; scored traces are added separately.
SKIP_FOLDERS = {"cache", "runs", "traces", "__pycache__"}


def main() -> int:
    with open(ROOT / "dataset" / "marketing_requests.csv", encoding="utf-8-sig", newline="") as handle:
        scored = [r["case_id"] for r in csv.DictReader(handle)]
    output = ROOT / "output.csv"
    if not output.exists():
        sys.exit("output.csv does not exist; run python code/main.py first")
    with open(output, encoding="utf-8", newline="") as handle:
        written = {r["case_id"]: r for r in csv.DictReader(handle)}
    problems = [c for c in scored if c not in written]
    traces = []
    for case_id in scored:
        path = CODE / "traces" / f"{case_id}.json"
        trace = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        if not trace or not trace["complete"] or trace["output"] != written.get(case_id):
            problems.append(case_id)
        else:
            traces.append(path)
    if problems:
        sys.exit(f"{len(set(problems))} scored cases are missing, incomplete or differ from output.csv, "
                 f"e.g. {sorted(set(problems))[:5]}")
    evaluation = (CODE / "evaluation" / "evaluation.md").read_text(encoding="utf-8")
    missing = [c for c in scored if f"| {c} |" not in evaluation]
    if missing:
        sys.exit(f"evaluation.md lacks a verdict for {len(missing)} cases; run python code/evaluation/main.py")

    files = [p for p in sorted(CODE.rglob("*"))
             if p.is_file() and not SKIP_FOLDERS & set(p.relative_to(CODE).parts[:-1]) and p.name != ".env"]
    secret = re.compile(rb"AQ\.[0-9A-Za-z_\-]{20,}|AIza[0-9A-Za-z_\-]{30,}")
    leaks = [p.name for p in files + traces if secret.search(p.read_bytes())]
    if leaks:
        sys.exit(f"possible API key in: {leaks[:5]}")
    with zipfile.ZipFile(ROOT / "code.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files + traces:
            archive.write(path, path.relative_to(CODE).as_posix())
    print(f"wrote {ROOT / 'code.zip'}: {len(files)} solution files and {len(traces)} scored traces")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
