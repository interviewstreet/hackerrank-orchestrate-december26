"""Writes the per-case verdicts and the token and cost report."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def verdict(result: dict) -> str:
    if result["problems"] or (result["judge"] and result["judge"]["verdict"] == "fail"):
        return "FAIL"
    return "PASS"


def steps(trace: dict | None) -> str:
    """The stages the agent went through for this case, as recorded in its trace."""
    if not trace:
        return "no trace available"
    named = []
    for step in trace["steps"]:
        name = step["step"]
        if name == "solve":
            name = f"solve:{step['family']}"
        elif name == "creative_gate":
            passed = sum(v["passes"] for v in step["verdicts"].values())
            name = f"creative_gate:{passed}/{len(step['verdicts'])} pass"
        named.append(name)
    return " > ".join(named)


def write_evaluation(path: Path, output: str, results: dict, run_errors: list[str], traces: dict) -> None:
    passed = sum(verdict(r) == "PASS" for r in results.values())
    judged = [r["judge"] for r in results.values() if r["judge"]]
    shown = Path(output).resolve()
    shown = shown.relative_to(ROOT).as_posix() if shown.is_relative_to(ROOT) else shown.name
    lines = ["# Evaluation", "", f"Output evaluated: `{shown}`",
             f"Cases: {len(results)}. PASS: {passed}. FAIL: {len(results) - passed}.",
             f"Run-level issues: {'; '.join(run_errors) or 'none'}.",
             f"Model-reviewed cases: {sum(j['verdict'] != 'not_run' for j in judged)} "
             f"(requested {len(judged)}).", "",
             "Every case is re-checked by code against the raw files (eligibility, caps, budget, gates, optimality, "
             "metrics, evidence dates, contract shape). `checks` means only those ran; `checks+model` adds a model "
             "review of the riskiest answers.", "",
             "| case_id | verdict | method | reason | steps |", "| --- | --- | --- | --- | --- |"]
    for case_id, result in results.items():
        judge = result["judge"]
        method = "checks+model" if judge and judge["verdict"] != "not_run" else "checks"
        notes = result["problems"] + (judge["issues"] if judge and judge["verdict"] == "fail" else [])
        reason = "; ".join(notes) or "no violation of eligibility, caps, budget, gates, metrics or evidence dates"
        text = reason.replace("|", "/").replace("\n", " ")[:400]
        lines.append(f"| {case_id} | {verdict(result)} | {method} | {text} | {steps(traces.get(case_id))} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def write_usage(path: Path, case_ids: list[str], traces: dict) -> None:
    """Totals come from the append-only ledger, so cached reuse is not counted twice."""
    records = []
    for name in ("ledger.jsonl", "decision_ledger.jsonl"):
        ledger = ROOT / "code" / "cache" / name
        if ledger.exists():
            records += [{"output_tokens": 0, **json.loads(x)}
                        for x in ledger.read_text(encoding="utf-8").splitlines() if x]

    def ident(r):  # cached calls carry a key; agent calls are identified by when and how large they were
        return (r["key"], r["model"]) if r.get("key") else (r.get("at"), r["model"], r["input_tokens"], r["output_tokens"])

    used = {ident(c) for t in traces.values() for c in t["model_calls"]}
    in_run = {ident(r): r for r in records if ident(r) in used}
    other = [r for r in records if ident(r) not in used]
    counted = {id(r) for r in in_run.values()}
    repeats = [r for r in records if ident(r) in used and id(r) not in counted]  # same request, executed again
    assert len(in_run) + len(repeats) + len(other) == len(records), "usage categories do not cover the ledger"

    def total(rows):
        return (len(rows), sum(r["input_tokens"] for r in rows), sum(r["output_tokens"] for r in rows),
                sum(r["cost_usd"] for r in rows))

    def table(rows):
        by_model = defaultdict(list)
        for r in rows:
            by_model[r["model"]].append(r)
        out = ["| model | calls | input tokens | output tokens | list-price cost USD |",
               "| --- | --- | --- | --- | --- |"]
        for model, found in [*sorted(by_model.items()), ("**total**", rows)]:
            c, i, o, usd = total(found)
            out.append(f"| {model} | {c:,} | {i:,} | {o:,} | {usd:.4f} |")
        return out

    calls, tokens_in, tokens_out, cost = total(list(in_run.values()))
    n = max(len(case_ids), 1)
    with_calls = sum(bool(t["model_calls"]) for t in traces.values())
    decisions = sum(r["model"].startswith("gemini-decision") for r in in_run.values())
    lines = ["# Token and cost report", "",
             "Provider: Google Gemini API. Costs are computed from the token counts each response reports, at the "
             "paid-tier list price read on 2026-12-12. They are list-price estimates, not a bill: calls made on the "
             "free tier are not charged.", "",
             "## Final run (produced the submitted output.csv)", "",
             "The model calls whose replies the submitted rows rest on, as recorded in the 500 case traces. The last "
             "rebuild replayed them from the local cache and made no new calls. Decision 1 and Deep Agents are off in "
             f"the default path; Decision 1 calls in this run: {decisions}.", "",
             f"- Cases: {len(case_ids)} ({with_calls} rest on at least one model call)",
             f"- Unique model calls: {calls}",
             f"- Input tokens: {tokens_in:,}; output tokens (incl. thinking): {tokens_out:,}; "
             f"total: {tokens_in + tokens_out:,}",
             f"- Estimated cost: ${cost:.4f}",
             f"- Per request: {(tokens_in + tokens_out) / n:,.0f} tokens, ${cost / n:.6f}", "",
             *table(list(in_run.values())), "",
             "## Repeat executions of final-run requests (not counted in the final run)", "",
             "Ledger entries for a request the final run also uses, executed more than once during development. The "
             "final run counts each such request once; the other executions are listed here so their spend is not lost.",
             "", *table(repeats), "",
             "## Development and experiments (other requests, not part of the final run)", "",
             "Superseded runs, evaluator model reviews and the Decision 1 and Deep Agents experiments.", "",
             *table(other), "",
             "## Cumulative: every recorded call", "",
             "Final run + repeat executions + development and experiments. Costs are rounded separately, so the rounded "
             "parts can differ from the rounded total by $0.0001.", "",
             *table(records)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
