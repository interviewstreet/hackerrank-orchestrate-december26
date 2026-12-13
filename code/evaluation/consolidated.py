"""Consolidated evaluation report: results (JSON), figures (PNG, 300 dpi) and consolidated_report.md. No model calls.

    python code/evaluation/analysis.py && python code/evaluation/verify_analysis.py
    python code/evaluation/consolidated.py [--benchmark FOLDER]

--benchmark ingests the per-case files of an agent benchmark run; without it the saved results/benchmark.json is used.
results/review.json holds the manual media review. Figures need matplotlib, which the agent itself does not.
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
import math
import statistics
import sys
import time
import unittest
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
EVAL = CODE / "evaluation"
RESULTS, FIGURES = EVAL / "results", EVAL / "figures"
sys.path[:0] = [str(CODE), str(EVAL)]
import analysis  # noqa: E402
from agent import agentic, solvers  # noqa: E402
from agent.data import Store, build_case, read_requests  # noqa: E402
from agent.decide import Decisions  # noqa: E402

BLUE, ORANGE, GREY, INK = "#2a78d6", "#eb6834", "#b4b2ac", "#0b0b0b"


def save(name: str, value) -> None:
    (RESULTS / name).write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


def load(name: str, default=None):
    path = RESULTS / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def figure(plt, name: str, fig) -> None:
    fig.savefig(FIGURES / name, dpi=300, bbox_inches="tight")
    plt.close(fig)


def style(plt) -> None:
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.color": "#e6e5e1", "grid.linewidth": 0.6, "axes.axisbelow": True,
                         "axes.edgecolor": GREY, "text.color": INK, "axes.titlesize": 10, "legend.frameon": False})


# ---------------------------------------------------------------- tests

class Collect(unittest.TextTestResult):
    def startTest(self, test):
        self._began = time.perf_counter()
        super().startTest(test)

    def _note(self, test, status):
        self.rows.append({"test": test.id(), "status": status, "seconds": round(time.perf_counter() - self._began, 3)})

    def addSuccess(self, test):
        super().addSuccess(test)
        self._note(test, "pass")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._note(test, "fail")

    def addError(self, test, err):
        super().addError(test, err)
        self._note(test, "error")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._note(test, "skip")


def run_tests() -> list[dict]:
    suite = unittest.defaultTestLoader.discover(str(CODE / "tests"), top_level_dir=str(CODE / "tests"))
    result = Collect(unittest.runner._WritelnDecorator(open(RESULTS / "tests.log", "w", encoding="utf-8")), True, 1)
    result.rows = []
    suite.run(result)
    result.stream.stream.close()
    (RESULTS / "tests.log").unlink()
    save("tests.json", result.rows)
    return result.rows


def coverage(cases) -> dict:
    """Requests each metamorphic relation runs over, following the slices in tests/test_metamorphic.py."""
    import test_metamorphic as relations
    holder = relations.Metamorphic
    holder.cases = [c for c, _, _ in cases]
    plain = holder.plain(holder)
    funded = sum(1 for c, g, b in cases if b and c in plain)
    part = {"records_after_the_cutoff": len(cases[::10]), "reports_and_notes_after": len(cases[::5]),
            "whole_run_is_reproducible": len(cases[::50]), "dropping_or_worsening": len(plain),
            "funded_ad_that_misses": funded}
    return {"part": part, "all": len(cases)}


# ---------------------------------------------------------------- sensitivity, intervals

def solve_all(store):
    csv.field_size_limit(10**8)
    cases = []
    for request in read_requests():
        trace = json.loads((CODE / "traces" / f"{request['case_id']}.json").read_text(encoding="utf-8"))
        case, gates = build_case(store, request), analysis.gates_of(trace)
        base = analysis.funded(solvers.solve(store, copy.deepcopy(case), gates))
        cases.append((case, gates, base))
    return cases


def budget_curve(store, cases) -> list[dict]:
    rows = []
    for step in range(50, 151, 5):
        factor = step / 100
        same = sum(set(analysis.funded(solvers.solve(store, analysis.with_budget(copy.deepcopy(c), factor), g))) == set(b)
                   for c, g, b in cases)
        rows.append({"budget_factor": factor, "same_placements": same, "cases": len(cases)})
    return rows


def example_switch(store, cases, certificates) -> dict:
    """The funded case with the smallest switching fall among those that fund something else afterwards."""
    by_id = {c.request["case_id"]: (c, g, b) for c, g, b in cases}
    best = None
    for item in certificates:
        for name, drop in item["sensitivity"]["outcome_drop_pct_that_switches"].items():
            case, gates, base = by_id[item["case_id"]]
            if drop is None or drop < 5 or len(case.pairs) < 2 or len(case.pairs) > 4:
                continue
            key = tuple(name.split("|"))
            changed = copy.copy(case)
            changed.pairs = [copy.copy(p) for p in case.pairs]
            for pair in changed.pairs:
                if solvers.key(pair) == key:
                    pair.outcomes = math.floor(pair.outcomes * (1 - drop / 100))
            after = analysis.funded(solvers.solve(store, changed, gates))
            if set(after) - set(base) and (best is None or drop < best[0]):
                best = (drop, item["case_id"], key)
    drop, case_id, key = best
    case, gates, base = by_id[case_id]
    series: dict = {}
    for percent in range(0, 41):
        changed = copy.copy(case)
        changed.pairs = [copy.copy(p) for p in case.pairs]
        for pair in changed.pairs:
            if solvers.key(pair) == key:
                pair.outcomes = math.floor(pair.outcomes * (1 - percent / 100))
        got = analysis.funded(solvers.solve(store, changed, gates))
        for pair in case.pairs:
            series.setdefault(f"{pair.ad_id} in {pair.scope_id}", []).append(got.get(solvers.key(pair), 0.0))
    return {"case_id": case_id, "shrunk": f"{key[0]} in {key[1]}", "switch_at_pct": drop,
            "series": {k: v for k, v in series.items() if any(v)}}


def margins(store, cases, certificates) -> list[dict]:
    rows = []
    by_id = {c.request["case_id"]: c for c, _, _ in cases}
    for item in certificates:
        request = by_id[item["case_id"]].request
        limit, sign = float(request["secondary_limit_pct"]), 1 if request["secondary_operator"] == ">=" else -1
        funded = {f"{f['ad']}|{f['scope']}" for f in item["certificate"]["funded"]}
        for name, unsure in item["uncertainty"].items():
            if name in funded and "secondary_pct_95" in unsure:
                low, high = sorted(sign * (v - limit) for v in unsure["secondary_pct_95"])
                rows.append({"case_id": item["case_id"], "pair": name, "low": low, "high": high,
                             "cohort": unsure["secondary_cohort"], "reading": unsure["limit_reading"]})
    return rows


def byar(count: int) -> tuple[float, float]:
    low = count * (1 - 1 / (9 * count) - analysis.Z / (3 * math.sqrt(count))) ** 3 if count else 0.0
    high = (count + 1) * (1 - 1 / (9 * (count + 1)) + analysis.Z / (3 * math.sqrt(count + 1))) ** 3
    return low, high


def small_counts() -> list[dict]:
    from verify_analysis import poisson_exact
    rows = []
    for count in range(0, 16):
        exact, approx = poisson_exact(count), byar(count)
        worst = max(abs(a - b) / b for a, b in zip(approx, exact) if b)
        used = analysis.cost_interval(1.0, count)
        used = (0.0 if used[1] is None else 1 / used[1], 1 / used[0])
        rows.append({"count": count, "exact": exact, "byar": approx, "used": used, "byar_error_pct": 100 * worst,
                     "used_error_pct": 100 * max(abs(a - b) / b for a, b in zip(used, exact) if b)})
    return rows


# ---------------------------------------------------------------- agent benchmark

def ingest(folder: Path) -> list[dict]:
    rows = []
    for path in sorted(folder.glob("case_*.json"), key=lambda p: int(p.stem[5:])):
        item = json.loads(path.read_text(encoding="utf-8"))
        trace = item["trace"]
        calls = trace.get("model_calls", [])
        own = json.loads((CODE / "traces" / path.name).read_text(encoding="utf-8"))["model_calls"]
        advisor = [c for c in own if c.get("purpose") != "deep_agent"]
        rows.append({
            "case_id": item["case_id"], "routing": item["routing"], "weak_v1": item["weak"],
            "v1": item["v1"], "agent": item["agent"], "tools": trace.get("tools", []),
            "rejections": trace.get("rejections", []), "delegations": len(trace.get("delegations", [])),
            "screened": len(trace.get("screened", [])), "error": trace.get("error", ""),
            "inspected": trace.get("inspected", []),
            "agent_usage": usage(calls), "advisor_usage": usage(advisor), "agent_wall_seconds": item["seconds"]})
    save("benchmark.json", rows)
    return rows


def usage(calls: list[dict]) -> dict:
    return {"calls": len(calls), "input_tokens": sum(c.get("input_tokens") or 0 for c in calls),
            "output_tokens": sum(c.get("output_tokens") or 0 for c in calls),
            "cost_usd": round(sum(c.get("cost_usd") or 0 for c in calls), 6),
            "seconds": round(sum(c.get("seconds") or 0 for c in calls), 1),
            "calls_without_timing": sum(1 for c in calls if c.get("seconds") is None)}


def intent_scores(rows) -> dict:
    """Decision 1 and the parser against single-annotator labels; requests readable either way are not scored."""
    labels = load("intent_labels.json", {})
    store, requests = Store(), {r["case_id"]: r for r in read_requests()}
    scored = {"parser": [0, 0], "decision_1": [0, 0]}
    cached = Decisions(enabled=False)  # recorded answers only; never calls the model
    for row in rows:
        question = requests[row["case_id"]]["question"]
        spec = build_case(store, requests[row["case_id"]]).spec
        answers = cached.ask(f"Client request to a marketing agency:\n{question}", agentic.QUESTIONS)
        parsed = {"wants_test": bool(spec["asks_test"]),
                  "wants_creative": bool(spec["asks_creative"] or spec["peer_idea"] or spec["new_brief"])}
        for name, value in parsed.items():
            truth = labels.get(row["case_id"], {}).get(name)
            if truth is None or answers is None:
                continue
            for who, said in (("parser", value), ("decision_1", float(answers[name]["noul"]) >= 0.5)):
                scored[who][0] += said == truth
                scored[who][1] += 1
    return scored


def summarise(rows, review) -> dict:
    def stat(values):
        ordered = sorted(values)
        return {"mean": round(statistics.mean(ordered), 4), "median": round(statistics.median(ordered), 4),
                "max": round(ordered[-1], 4), "total": round(sum(ordered), 4)}

    out = {"cases": len(rows), "routes": {}, "planned": 0, "inspected_media": 0, "accepted_gates": 0,
           "delegations": sum(r["delegations"] for r in rows),
           "v1_weak": [r["case_id"] for r in rows if r["weak_v1"]]}
    for row in rows:
        out["routes"][row["routing"]["route"]] = out["routes"].get(row["routing"]["route"], 0) + 1
        out["planned"] += "write_todos" in row["tools"]
        out["inspected_media"] += "inspect_creative" in row["tools"]
        out["accepted_gates"] += bool(row["agent"])
    for who in ("v1", "agent"):
        judged = [review[r["case_id"]][who] for r in rows if r[who] and r["case_id"] in review]
        out[f"{who}_review"] = {"drafts": len(judged),
                                **{k: sum(bool(j[k]) for j in judged) for k in ("factual", "useful")},
                                "accepted": sum(bool(j["factual"] and j["useful"]) for j in judged)}
    for who, field in (("advisor", "advisor_usage"), ("agent", "agent_usage")):
        out[who] = {k: stat([r[field][k] for r in rows]) for k in
                    ("calls", "input_tokens", "output_tokens", "cost_usd", "seconds")}
        out[who]["calls_without_timing"] = sum(r[field]["calls_without_timing"] for r in rows)
    out["intent"] = intent_scores(rows)
    return out


# ---------------------------------------------------------------- figures

def draw(plt, curve, drops, switch, spread, small, tests, rows, summary) -> None:
    fig, (left, right) = plt.subplots(1, 2, figsize=(9, 3.4))
    left.plot([r["budget_factor"] for r in curve], [100 * r["same_placements"] / r["cases"] for r in curve],
              color=BLUE, lw=2, marker="o", ms=3)
    left.axvline(1, color=GREY, lw=1)
    left.set(title="Allocation stability under budget changes", xlabel="budget as a multiple of the request",
             ylabel="cases funding the same placements (%)", ylim=(0, 102))
    xs = list(range(1, 91))
    right.step(xs, [100 * sum(d is not None and d <= x for d in drops) / len(drops) for x in xs], color=BLUE, lw=2)
    right.set(title=f"Decision switching thresholds ({len(drops)} funded placements)",
              xlabel="fall in one placement's outcome count (%)", ylabel="selection changed (%)", ylim=(0, 102))
    figure(plt, "sensitivity.png", fig)

    fig, ax = plt.subplots(figsize=(7, 3.4))
    for index, (name, values) in enumerate(switch["series"].items()):
        ax.step(range(len(values)), values, where="post", lw=2, color=[BLUE, ORANGE, INK, GREY][index], label=name)
    ax.axvline(switch["switch_at_pct"], color=GREY, ls="--", lw=1)
    ax.set(title=f"{switch['case_id']}: allocation as {switch['shrunk']} loses outcomes",
           xlabel="fall in outcome count (%)", ylabel="allocation (USD)")
    ax.legend()
    figure(plt, "switching_example.png", fig)

    fig, ax = plt.subplots(figsize=(8, 4))
    ordered = sorted(spread, key=lambda r: (r["low"] + r["high"]) / 2)
    for colour, reading, label in ((BLUE, "interval wholly passes", "whole interval passes"),
                                   (ORANGE, "interval straddles the limit", "interval straddles the limit")):
        chosen = [(i, r) for i, r in enumerate(ordered) if r["reading"] == reading]
        ax.vlines([i for i, _ in chosen], [r["low"] for _, r in chosen], [r["high"] for _, r in chosen],
                  color=colour, lw=0.7, label=f"{label} ({len(chosen)})")
    ax.axhline(0, color=INK, lw=1)
    ax.set(title="95% Wilson interval of each funded placement's secondary rate against the client's limit",
           xlabel="funded placements, ordered by interval midpoint",
           ylabel="points past the limit (above 0 passes)")
    ax.legend(loc="lower right")
    figure(plt, "intervals.png", fig)

    fig, (left, right) = plt.subplots(1, 2, figsize=(9, 3.4))
    counts = [r["count"] for r in small]
    for offset, key, colour, label in ((-0.18, "exact", BLUE, "exact (Garwood)"), (0.18, "byar", ORANGE, "Byar")):
        left.vlines([c + offset for c in counts], [r[key][0] for r in small], [r[key][1] for r in small],
                    color=colour, lw=3, label=label)
    left.set(title="95% interval for the expected count", xlabel="observed outcomes", ylabel="expected count")
    left.legend()
    right.plot(counts, [r["byar_error_pct"] for r in small], color=ORANGE, marker="o", lw=2, label="Byar everywhere (before)")
    right.plot(counts, [r["used_error_pct"] for r in small], color=BLUE, marker="s", lw=2, label="exact below 5 (now)")
    right.set(title="Worst bound error against exact", xlabel="observed outcomes", ylabel="relative error (%)")
    right.legend()
    figure(plt, "small_sample.png", fig)

    chosen = [t for t in tests if t["test"].startswith("test_metamorphic")]
    fig, ax = plt.subplots(figsize=(8, 0.3 * len(chosen) + 1))
    names = [t["test"].split(".")[-1].removeprefix("test_").replace("_", " ") for t in chosen]
    ax.barh(names, [t["cases"] for t in chosen], color=[BLUE if t["status"] == "pass" else ORANGE for t in chosen],
            height=0.6)
    for index, test in enumerate(chosen):
        ax.text(test["cases"] + 6, index, f"{test['cases']} {test['status']}", va="center", fontsize=8)
    ax.invert_yaxis()
    ax.set(title=f"Metamorphic relations: {sum(t['status'] == 'pass' for t in chosen)} of {len(chosen)} pass",
           xlabel="requests each relation is checked on", xlim=(0, 580))
    figure(plt, "metamorphic.png", fig)

    if not rows:
        return
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.4))
    total = summary["cases"]
    groups = ["passed\nautomated gates", "factual on\nmedia review", "factual and\nuseful"]
    for offset, who, colour, label in ((-0.2, "v1", BLUE, "Enhanced V1"), (0.2, "agent", ORANGE, "Deep Agent")):
        judged = summary[f"{who}_review"]
        values = [judged["drafts"], judged["factual"], judged["accepted"]]
        bars = axes[0].bar([i + offset for i in range(3)], values, width=0.38, color=colour, label=label)
        axes[0].bar_label(bars, fontsize=8)
    axes[0].set(title=f"Drafts for the {total} model-drafted cases", ylim=(0, total * 1.25))
    axes[0].set_xticks(range(3), groups, fontsize=7)
    axes[0].legend()
    for ax, key, title in ((axes[1], "seconds", "Model time per case (s)"), (axes[2], "cost_usd", "List-price cost per case (USD)")):
        data = [[r["advisor_usage"][key] for r in rows], [r["agent_usage"][key] for r in rows]]
        boxes = ax.boxplot(data, widths=0.5, patch_artist=True, medianprops={"color": INK})
        for patch, colour in zip(boxes["boxes"], (BLUE, ORANGE)):
            patch.set_facecolor(colour)
        ax.set_xticks([1, 2], ["Enhanced V1", "Deep Agent\n(added on top)"])
        ax.set_title(title)
    figure(plt, "agentic.png", fig)


# ---------------------------------------------------------------- report

def table(head, rows) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head),
            *["| " + " | ".join(str(v) for v in row) + " |" for row in rows], ""]


def report(verification, certificates, curve, drops, switch, spread, small, tests, rows, summary, review) -> str:
    checked, problems = verification["checked"], verification["problems"]
    funded = sum(len(c["certificate"]["funded"]) for c in certificates)
    reasons: dict = {}
    for item in certificates:
        for entry in item["certificate"]["not_funded"]:
            reasons[entry["why"]] = reasons.get(entry["why"], 0) + 1
    meta = [t for t in tests if t["test"].startswith("test_metamorphic")]
    passed = sum(t["status"] == "pass" for t in tests)
    straddle = sum(r["reading"] == "interval straddles the limit" for r in spread)
    sample = next(c for c in certificates if len(c["certificate"]["funded"]) >= 2 and c["certificate"]["not_funded"])
    cert = sample["certificate"]
    tight = max((r for r in spread if r["reading"] == "interval straddles the limit"), key=lambda r: r["high"] - r["low"])
    weak_counts = sum(1 for c in certificates for u in c["uncertainty"].values() if "insufficient_evidence" in u)
    pairs = sum(len(c["uncertainty"]) for c in certificates)
    at = {r["budget_factor"]: r["same_placements"] for r in curve}

    out = ["# Consolidated evaluation", "",
           "Generated by `consolidated.py` from the finished 500-case run. Machine-readable results are in `results/`, "
           "figures in `figures/`.", "", "## Decisions", ""]
    out += table(("component", "evidence", "decision"), [
        ("Decision certificates", f"{checked['certificates']} certificates, {len(problems['certificate'])} problems", "Accept"),
        ("Sensitivity analysis", f"{checked['thresholds']} thresholds, {len(problems['sensitivity'])} problems", "Accept"),
        ("Uncertainty quantification", f"{checked['intervals']} intervals, {len(problems['uncertainty'])} problems",
         "Accept, as a reported caveat; it does not change allocations"),
        ("Metamorphic tests", f"{sum(t['status'] == 'pass' for t in meta)}/{len(meta)} pass", "Accept"),
        ("Decision 1", review.get("decision_1", {}).get("evidence", "pending"),
         review.get("decision_1", {}).get("decision", "pending")),
        ("Deep Agents", review.get("deep_agents", {}).get("evidence", "pending"),
         review.get("deep_agents", {}).get("decision", "pending")),
    ])

    out += ["## 1. Decision certificates", "",
            "**Method.** For request *r* with budget *B*, pair *p* (ad, market scope) has settled outcomes *nₚ*, spend "
            "*sₚ* and secondary rate *qₚ = 100·kₚ/mₚ*. A pair is usable when its records are dated on or before "
            "`as_of`, it is cleared to run, *qₚ* meets the limit and its ceiling is positive. Usable pairs are ranked "
            "by cost per outcome *sₚ/nₚ* (or by the objective the request names) and filled: "
            "*aₚ = min(B − Σa, cap(scope) − used, ceilingₚ)*. Booking and bundle rules replace the fill where the "
            "request quotes them. The certificate records objective, funded amounts, unallocated amount, binding "
            "constraints, a reason for every unfunded pair, evidence IDs and assumptions.", "",
            f"**Coverage.** {checked['certificates']} certificates, {funded} funded placements, {checked['evidence']} "
            f"evidence references. **Failed checks: {len(problems['certificate'])}.** Checked: funded amounts equal the "
            "output row; objective, budget and remainder match; every cited record exists and is visible at the cutoff; "
            "budget and scope-cap binding flags are true; each stated exclusion reason holds in facts re-derived from "
            "the raw records.", "",
            "**Optimality claims** are limited to what was checked: ranked fill re-verified by the evaluator, and "
            "exhaustive enumeration for bundles and bookings. No global optimality is claimed for observational data.",
            "",
            f"**Example, {sample['case_id']}** (budget ${cert['budget_usd']:g}, objective `{cert['objective']}`): funded "
            + "; ".join(f"{f['ad']} in {f['scope']} ${f['usd']:g}" for f in cert["funded"])
            + f"; unallocated ${cert['unallocated_usd']:g}; binding: {', '.join(cert['binding_constraints']) or 'none'}; "
            f"rejected {cert['not_funded'][0]['ad']} in {cert['not_funded'][0]['scope']}: "
            f"*{cert['not_funded'][0]['why']}*.", ""]
    out += table(("most common reason a pair was not funded", "pairs"),
                 sorted(reasons.items(), key=lambda kv: -kv[1])[:6])
    out += ["**Limits and independence.** The verifier derives facts from raw records (`checks.py`) and restates the "
            "rules, but shares the request parser and the clearance verdicts with the agent, and was written by the "
            "same author. **Decision: accept.**", ""]

    out += ["## 2. Counterfactual and sensitivity analysis", "",
            "**Method.** Budget: re-solve with *B′ = f·B*. Performance: for each funded pair replace *n* by "
            "*⌊n(1 − d/100)⌋* for *d = 1…90* and report the smallest *d* that changes the funded set.", "",
            f"**Coverage.** {checked['thresholds']} thresholds and {checked['budget_points']} budget points re-derived "
            f"exhaustively by a second allocator: **{len(problems['sensitivity'])} disagreements.** Not re-derived: "
            f"{funded - checked['thresholds']} funded placements in bundle requests (no threshold exists) or "
            "worst-case projections (covered by the evaluator).", "",
            f"**Results.** Same placements funded at 0.5×: {at[0.5]}, 0.9×: {at[0.9]}, 1.1×: {at[1.1]}, 1.5×: "
            f"{at[1.5]} of {curve[0]['cases']}. A fall of at most 10% in one outcome count changes the choice for "
            f"{sum(d is not None and d <= 10 for d in drops)} of {len(drops)} funded placements; no fall up to 90% "
            f"changes it for {sum(d is None for d in drops)}.", "",
            "![Budget stability and switching thresholds](figures/sensitivity.png)", "",
            f"**Example, {switch['case_id']}:** at a {switch['switch_at_pct']}% fall in the outcomes of "
            f"{switch['shrunk']} the money moves to another placement.", "",
            "![Switching example](figures/switching_example.png)", "",
            "**Limits.** One input is moved at a time; joint changes are not explored. Thresholds are whole percents. "
            "They describe the rule's behaviour, not the probability of such a fall. **Decision: accept.**", ""]

    out += ["## 3. Uncertainty quantification", "",
            "**Method.** Secondary rate, Wilson score interval with *z = 1.96*, *p̂ = k/n*: "
            "*(p̂ + z²/2n ± z·√(p̂(1−p̂)/n + z²/4n²)) / (1 + z²/n)*. Cost per outcome *s/λ*, where the count is treated "
            "as Poisson: the bounds on *λ* are exact (Garwood) below 5 outcomes and Byar's "
            "*k(1 − 1/9k − z/3√k)³* and *(k+1)(1 − 1/9(k+1) + z/3√(k+1))³* from 5 up. Zero outcomes give no upper cost "
            f"bound. Fewer than {analysis.MIN_OUTCOMES} outcomes or a cohort below {analysis.MIN_COHORT} is flagged "
            "`insufficient_evidence`.", "",
            f"**Coverage.** {checked['intervals']} secondary intervals checked against a numerical solution of the "
            f"score equation and {checked['poisson']} count intervals against the exact Poisson solution: "
            f"**{len(problems['uncertainty'])} failures.** {weak_counts} of {pairs} pairs are flagged as insufficient "
            f"evidence. Of {len(spread)} funded placements with a secondary interval, {straddle} "
            f"({100 * straddle / len(spread):.0f}%) straddle the client's limit.", "",
            "![Intervals against the client limit](figures/intervals.png)", "",
            f"**Example, {tight['case_id']}** ({tight['pair']}, cohort {tight['cohort']}): the interval reaches from "
            f"{tight['low']:+.1f} to {tight['high']:+.1f} points past the limit, so passing is not established.", "",
            "**Small-sample correction.** Byar alone was off by up to "
            f"{max(r['byar_error_pct'] for r in small[:5]):.1f}% below 5 outcomes; with exact bounds there the error is "
            f"0 by construction, and the worst from 5 to 15 is {max(r['used_error_pct'] for r in small[5:]):.1f}%.", "",
            "![Small-sample correction](figures/small_sample.png)", "",
            "**Limits.** Observational data: the intervals cover sampling noise only, not differences between audiences "
            "or periods, and are not guarantees. Allocation uses point estimates, as the task's rules do. "
            "**Decision: accept as a disclosed caveat.**", ""]

    out += ["## 4. Metamorphic testing and edge cases", "",
            "**Method.** Relations that must hold between a solve and a solve of changed inputs *x′*: spend ≤ budget "
            "and caps; order of inputs and repetition leave the result unchanged; adding an ineligible ad or "
            "post-cutoff records changes nothing; *B′ > B* never funds less; *B′ = 0* funds nothing; a looser limit "
            "excludes no more; removing or worsening an unfunded ad changes nothing; a funded ad made to miss the limit "
            "is dropped; two offline runs give identical rows.", "",
            f"**Results.** {len(meta)} metamorphic tests, {sum(t['status'] == 'pass' for t in meta)} pass. Whole suite: "
            f"{passed} of {len(tests)} pass. Most relations run on all 500 requests; slower ones on every 5th, 10th or "
            "50th, and two on the requests that use plain ranked filling.", "",
            "![Metamorphic results](figures/metamorphic.png)", "",
            "**Example.** `a funded ad that misses the limit is dropped`: the funded pair's numerator is set so its "
            "rate fails, and the pair must leave the allocation.", "",
            "**Limits.** A relation shows consistency, not that the underlying rule is the client's intent. "
            "**Decision: accept.**", ""]

    out += ["## 5. Decision 1 and Deep Agents against Enhanced V1", ""]
    if not rows:
        return "\n".join(out + ["Benchmark not ingested.", ""])
    out += ["**Method.** The same case, lead ad, peer and constraints go to the advisor (V1) and to the Deep Agent, "
            "both on all model-drafted cases. V1 with Decision 1 alone produces V1's output by design: routing cannot "
            "edit a draft. In production the unified path runs the agent only where V1's draft is weak or missing. "
            "Every draft was then reviewed against the served media: *factual* (every claim about the media, records or "
            "sources is true) and *useful* (one testable change that is not already there and respects the signed notes).", ""]
    v, a = summary["v1_review"], summary["agent_review"]
    out += table(("measure", "Enhanced V1", "V1 + Decision 1", "Unified (agent on weak only)", "Deep Agent on every case"), [
        ("cases", summary["cases"], summary["cases"], summary["cases"], summary["cases"]),
        ("drafts passing automated gates", v["drafts"], v["drafts"], v["drafts"], summary["accepted_gates"]),
        ("factual on media review", v["factual"], v["factual"], v["factual"], a["factual"]),
        ("factual and useful", v["accepted"], v["accepted"], v["accepted"], a["accepted"]),
        ("model calls, total", summary["advisor"]["calls"]["total"], "+1 per case", review.get("unified_calls", "-"),
         summary["agent"]["calls"]["total"] + summary["advisor"]["calls"]["total"]),
        ("list-price cost, total USD", summary["advisor"]["cost_usd"]["total"], "about the same",
         review.get("unified_cost", "-"),
         round(summary["agent"]["cost_usd"]["total"] + summary["advisor"]["cost_usd"]["total"], 4)),
        ("median model seconds per case", summary["advisor"]["seconds"]["median"], "-", "-",
         f"+{summary['agent']['seconds']['median']}"),
    ])
    out += ["![Agent comparison](figures/agentic.png)", "",
            f"**Execution evidence.** Planning tool called in {summary['planned']} of {summary['cases']} runs, media "
            f"inspected in {summary['inspected_media']}, delegations to sub-agents: {summary['delegations']}. Routes: "
            + ", ".join(f"{k} {n}" for k, n in summary["routes"].items()) + ". Input tokens: agent "
            f"{summary['agent']['input_tokens']['total']:,.0f}, advisor {summary['advisor']['input_tokens']['total']:,.0f}. "
            f"Timing is missing for {summary['advisor']['calls_without_timing']} early advisor calls, which are not "
            "counted in its seconds.", "",
            f"**Intent.** Correct on labelled intents: parser {summary['intent']['parser'][0]}/"
            f"{summary['intent']['parser'][1]}, Decision 1 {summary['intent']['decision_1'][0]}/"
            f"{summary['intent']['decision_1'][1]}. {review.get('routing_note', '')}", ""]
    out += table(("case", "route", "agent outcome", "V1 review", "agent review"), [
        (r["case_id"], r["routing"]["route"],
         "passed gates" if r["agent"] else "no accepted draft",
         review.get(r["case_id"], {}).get("v1", {}).get("note", "-"),
         review.get(r["case_id"], {}).get("agent", {}).get("note", r["rejections"][-1][:90] if r["rejections"] else
                                                          r["error"][:90] or "-")) for r in rows])
    out += ["**Why agent candidates failed.** " + review.get("failures", "pending"), "",
            "**Limits.** 25 cases, one run each, one reviewer (the author of the system, not blind to which system wrote "
            "a draft). Retrieval relevance and planning quality were inspected, not scored against a reference. "
            "Differences of a case or two are not significant.", ""]
    times = load("timestamps.json")
    out += ["## 6. Cited times against the footage", "",
            "Section 5 reviews the drafts as the models wrote them. Three of V1's cited a time about 0.3 to 1.3 s off "
            "(cases 170, 300, 456), which every automated gate had passed. `agent/timing.py` now narrows a cited range to "
            "the frame-verified interval of the element it describes (`agent/observations.json`, keyed by ad): the "
            "Stripe closing card from 45.1 s, the Quick Share title from 9.1 to 11.3 s. Only those three rows changed, "
            "and only in their time ranges. With the correction, no error from the media review remains in V1's 25 "
            "drafts; case_160's emoji-only test is still weak.", "",
            f"**Check** (`timestamps.py`, no model calls): {times['observations']} recorded intervals confirmed against "
            f"frame changes, {times['ranges_checked']} cited ranges examined, **{len(times['failures'])} failures**. "
            f"{len(times['spans_a_cut'])} citations span a hard cut and are listed in `results/timestamps.json`; a cut "
            "alone does not show that a citation is wrong.", "",
            "**Limits.** Enforced only for elements someone has checked frame by frame; other times are not proven by "
            "this check. The corrected end card is on screen for about 1.2 s, so the proposed overlay in cases 170 and "
            "300 has little reading time.", ""]
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--benchmark")
    args = parser.parse_args()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    RESULTS.mkdir(exist_ok=True)
    FIGURES.mkdir(exist_ok=True)
    style(plt)
    verification = load("verification.json")
    certificates = [json.loads(line) for line in open(EVAL / "certificates.jsonl", encoding="utf-8")]
    store = Store()
    cases = solve_all(store)
    curve = budget_curve(store, cases)
    drops = [d for c in certificates for d in c["sensitivity"]["outcome_drop_pct_that_switches"].values()]
    switch = example_switch(store, cases, certificates)
    spread, small, tests = margins(store, cases, certificates), small_counts(), run_tests()
    covered = coverage(cases)
    for test in tests:
        test["cases"] = next((n for part, n in covered["part"].items() if part in test["test"]), covered["all"])
    save("tests.json", tests)
    rows = ingest(Path(args.benchmark)) if args.benchmark else load("benchmark.json", [])
    review = load("review.json", {})
    summary = summarise(rows, review) if rows else {}
    save("sensitivity.json", {"budget_curve": curve, "switch_drops_pct": drops, "example": switch})
    save("uncertainty.json", {"funded_margins": spread, "small_counts": small})
    save("agentic_summary.json", summary)
    draw(plt, curve, drops, switch, spread, small, tests, rows, summary)
    (EVAL / "consolidated_report.md").write_text(
        report(verification, certificates, curve, drops, switch, spread, small, tests, rows, summary, review) + "\n",
        encoding="utf-8", newline="\n")
    print("wrote consolidated_report.md;", sum(t["status"] == "pass" for t in tests), "of", len(tests), "tests pass")


if __name__ == "__main__":
    main()
