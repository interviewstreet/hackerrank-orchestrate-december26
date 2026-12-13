"""Break the production rules on purpose and count which checker notices.

    python code/evaluation/mutation_test.py

A parsing fault is injected twice. In the parser itself, the production integrity check also sees the broken
reading and should stop the case. Downstream of that check (build_case), production cannot tell and only an
outside checker can. A case counts only if the mutation changed its allocation; the submitted checker
(checks.py) and the new verifier (independent.py) then look at the broken row. Model replies come from the cache.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CODE), str(CODE / "evaluation")]

import checks  # noqa: E402
import independent  # noqa: E402
import verify_discrete  # noqa: E402
from agent import data, pipeline, solvers, textrules  # noqa: E402
from agent.llm import LLM  # noqa: E402

REAL_PARSE, REAL_BUILD, REAL_UNIT = textrules.parse_request, pipeline.build_case, solvers.unit_value


def _drop(*names):
    def parse(row):
        spec = REAL_PARSE(row)
        for name in names:
            spec.pop(name, None)
        return spec
    return parse


def _greedy_parse(row):
    return {**REAL_PARSE(row), "family": "greedy"}


def _after_build(change):
    def build(store, request):
        case = REAL_BUILD(store, request)
        change(case.spec)
        return case
    return build


def _lost(name):
    return _after_build(lambda spec: spec.pop(name, None))


def _always(rate, operator, limit):
    return None if rate is None else True


REAL_MEETS = solvers.meets


def _reversed(rate, operator, limit):
    return REAL_MEETS(rate, ">=" if operator == "<=" else "<=", limit)


def _loosened(rate, operator, limit):
    return REAL_MEETS(rate, operator, limit + (0.5 if operator == "<=" else -0.5))


def _later(store, request):
    as_of = (date.fromisoformat(request["as_of"]) + timedelta(days=7)).isoformat()
    return REAL_BUILD(store, {**request, "as_of": as_of})


PARSER_FAULTS = {"shared cap": "shared_cap", "minimum outcomes": "min_outcomes", "contribution values": "ad_values",
                 "per-market cap": "per_market_cap", "safety check": "zero_metric"}
MUTATIONS = {
    **{f"parser loses {label}": [(textrules, "parse_request", _drop(key))] for label, key in PARSER_FAULTS.items()},
    "parser loses single-booking rule": [(textrules, "parse_request", _greedy_parse)],
    **{f"solver never gets {label}": [(pipeline, "build_case", _lost(key))] for label, key in PARSER_FAULTS.items()},
    "solver never gets single-booking rule": [(pipeline, "build_case",
                                               _after_build(lambda spec: spec.update(family="greedy")))],
    "secondary limit ignored": [(solvers, "meets", _always)],
    "secondary operator reversed": [(solvers, "meets", _reversed)],
    "secondary limit loosened by half a point": [(solvers, "meets", _loosened)],
    "minimum outcomes weakened by one": [(pipeline, "build_case", _after_build(
        lambda spec: spec.update(min_outcomes=spec["min_outcomes"] - 1) if "min_outcomes" in spec else None))],
    "per-market cap loosened by one point": [(pipeline, "build_case", _after_build(
        lambda spec: spec.update(per_market_cap=spec["per_market_cap"] + 1) if "per_market_cap" in spec else None))],
    "evidence cutoff moved a week later": [(pipeline, "build_case", _later)],
    "ad ceilings ignored": [(solvers, "_capacity_cap", lambda pair: float("inf"))],
    "incentive not subtracted": [(solvers, "unit_value",
                                  lambda case, pair: None if REAL_UNIT(case, pair) is None else
                                  REAL_UNIT(case, pair) + float(case.request["incentive_cost_usd"] or 0))],
}


def allocations(row: dict) -> list:
    return json.loads(row["allocations_json"])


def main() -> None:
    store, llm = data.Store(), LLM(enabled=False)
    requests = data.read_requests()
    records, raw = checks.Records(), independent.Raw()
    normal = {r["case_id"]: pipeline.run_case(store, llm, r)[0] for r in requests}
    results = {}
    for name, patches in MUTATIONS.items():
        saved = [(module, attr, getattr(module, attr)) for module, attr, _ in patches]
        for module, attr, new in patches:
            setattr(module, attr, new)
        changed, stopped = [], 0
        try:
            for request in requests:
                try:
                    row, trace = pipeline.run_case(store, llm, request)
                except Exception:  # a crash is noticed without any checker
                    continue
                if trace.get("abstained") and allocations(normal[request["case_id"]]):
                    stopped += 1
                elif allocations(row) != allocations(normal[request["case_id"]]):
                    gate = next((s for s in trace["steps"] if s["step"] == "creative_gate"), {"verdicts": {}})
                    blocked = {tuple(k.split("|")) for k, v in gate["verdicts"].items() if not v["passes"]}
                    changed.append((request, row, blocked))
        finally:
            for module, attr, old in saved:
                setattr(module, attr, old)
        old = sum(bool(checks.check(records, q, row)) or bool(verify_discrete.check(records, q, row, blocked)[1])
                  for q, row, blocked in changed)
        new = sum(any(f["kind"] != "abstention" for f in independent.check_case(raw, request, row))
                  for request, row, _ in changed)
        results[name] = {"stopped_by_production_check": stopped, "allocations_changed": len(changed), "submitted_checker_flags": old,
                         "independent_verifier_flags": new}
        print(f"{name:40} stopped {stopped:3}  changed {len(changed):4}  submitted checker {old:4}  independent {new:4}", flush=True)
    out = CODE / "evaluation" / "results" / "mutation.json"
    out.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
