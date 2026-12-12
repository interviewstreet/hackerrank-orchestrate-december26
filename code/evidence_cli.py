from __future__ import annotations
import argparse
import json
import logging
from pathlib import Path
from evidence import EvidenceEngine

def main() -> None:
    parser = argparse.ArgumentParser(description="Print a cutoff-aware case evidence package")
    parser.add_argument("case_id")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    payload = EvidenceEngine(args.root).build_case_evidence(args.case_id).to_json()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8", newline="\n")
    else:
        print(payload)

if __name__ == "__main__": main()
