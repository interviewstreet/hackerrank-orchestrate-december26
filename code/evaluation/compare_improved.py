"""Submitted run against the improved run, measured the same way. No model calls.

    python code/evaluation/compare_improved.py ../hackerrank code/runs/candidate

The first argument is the untouched submitted checkout, the second the improved full run. Writes
results/comparison.json and the charts in figures/.
"""
from __future__ import annotations

import collections
import csv
import json
import re
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent
sys.path[:0] = [str(CODE), str(HERE), str(HERE / "heldout")]

import checks  # noqa: E402
import independent  # noqa: E402
import measure  # noqa: E402
import measure_typed  # noqa: E402
from agent import integrity, recovery  # noqa: E402
from agent.data import read_requests  # noqa: E402
from agent.decide import Decisions  # noqa: E402

TRACE_ITEMS = {
    "request text with cutoff": lambda t, s: "request" in s,
    "constraints with source spans": lambda t, s: "constraint_integrity" in s,
    "parse status": lambda t, s: "constraint_integrity" in s,
    "execution path and fallback rule": lambda t, s: "execution_path" in s,
    "evidence used and excluded": lambda t, s: "evidence" in s,
    "every check for every placement": lambda t, s: "decision_records" in s,
    "optimization steps": lambda t, s: "optimization" in s,
    "completeness validation": lambda t, s: "completeness" in s,
    "model calls": lambda t, s: "model_calls" in t,
}


def rows(path: Path) -> dict:
    csv.field_size_limit(10**8)
    with open(path, encoding="utf-8", newline="") as handle:
        return {r["case_id"]: r for r in csv.DictReader(handle)}


def run_figures(output: Path, traces: Path) -> dict:
    found = rows(output)
    present: collections.Counter = collections.Counter()
    seconds, claims = [], collections.Counter()
    for case_id in found:
        trace = json.loads((traces / f"{case_id}.json").read_text(encoding="utf-8"))
        steps = {s["step"]: s for s in trace["steps"]}
        present.update(name for name, has in TRACE_ITEMS.items() if has(trace, steps))
        seconds.append(trace["seconds"])
        claims.update(c["status"] for c in steps.get("claim_provenance", {}).get("claims", []))
    verifier = independent.check(output)
    database, requests = checks.Records(), {r["case_id"]: r for r in checks.requests()}
    math_problems = sum(bool(checks.check(database, requests[k], row)) for k, row in found.items())
    return {
        "cases": len(found),
        "independent_violations": sum(f["kind"] == "violation" for c in verifier["cases"].values() for f in c),
        "independent_disagreements": sum(f["kind"] == "disagreement" for c in verifier["cases"].values() for f in c),
        "submitted_checker_failing_cases": math_problems,
        "trace_items_present_pct": {k: round(100 * present[k] / len(found), 1) for k in TRACE_ITEMS},
        "claim_provenance": dict(claims),
        "recommendations": sum(len(json.loads(r["creative_recommendations_json"])) for r in found.values()),
        "cases_saying_no_change": sum("no single change could be supported" in r["creative_recommendations_json"]
                                      for r in found.values()),
    }


def rewrites() -> dict:
    """How many whole-request rewrites of the fourth set each engine stopped."""
    previous = json.loads((HERE / "heldout" / "engine_round2_fresh4_labels_corrected.json").read_text(encoding="utf-8"))
    items = measure_typed.load(HERE / "heldout" / "fresh4_labels_corrected.jsonl")
    items = [i for i in items if i["label"] == "rewrite"]
    reader = recovery.resolver(Decisions(enabled=False))
    stopped = {name: sum(not integrity.assess(request, resolver).ok for _, request, _, _ in measure_typed.trials(items))
               for name, resolver in (("rules", None), ("recovery", reader))}
    return {"requests": len(items), "round2": previous["trials"]["rewrites_stopped"], **stopped}


def main() -> None:
    before_root, after_dir = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    before = run_figures(before_root / "output.csv", before_root / "code" / "traces")
    after = run_figures(after_dir / "output.csv", after_dir / "traces")
    a, b = rows(before_root / "output.csv"), rows(after_dir / "output.csv")
    changed = collections.Counter(c for k in a for c in a[k] if a[k][c] != b[k][c])

    # Constraint extraction against the independent reading, on the supplied requests.
    names = {"shared_cap": "shared_cap", "values": "ad_values", "min_outcomes": "min_outcomes",
             "single_booking": "single_booking", "bundle": "bundle", "per_market_cap": "per_market_cap",
             "zero_misroutes": "zero_metric", "worst_case": "worst_case"}
    both = only_verifier = only_engine = 0
    started = time.perf_counter()
    requests = read_requests() + read_requests("sample_marketing_requests.csv")
    reports = [integrity.assess(r) for r in requests]
    check_ms = 1000 * (time.perf_counter() - started) / len(requests)
    for request, report in zip(requests, reports):
        theirs = {names[k] for k in independent.obligations(request)[0] if k in names}
        mine = {c.type for c in report.constraints} & set(names.values())
        both += len(theirs & mine)
        only_verifier += len(theirs - mine)
        only_engine += len(mine - theirs)

    ledger = lambda root, name: [json.loads(x) for x in (root / "code" / "cache" / name).read_text(
        encoding="utf-8").splitlines() if x]
    spent = {}
    for name in ("ledger.jsonl", "decision_ledger.jsonl"):
        new = ledger(CODE.parent, name)[len(ledger(before_root, name)):]
        spent[name.split(".")[0]] = {
            "calls": len(new), "input_tokens": sum(r.get("input_tokens", 0) for r in new),
            "output_tokens": sum(r.get("output_tokens", 0) for r in new),
            "list_price_usd": round(sum(r.get("cost_usd", 0) for r in new), 4)}

    result = {
        "submitted": before, "improved": after,
        "output_columns_changed_cases": dict(changed),
        "constraint_reading": {"requests": len(requests), "complete": sum(r.ok for r in reports),
                               "rules_found_by_both": both, "only_independent_reader": only_verifier,
                               "only_integrity_check": only_engine, "mean_check_ms": round(check_ms, 2)},
        "heldout": {name: measure.measure(HERE / "heldout" / f"{name}.jsonl") for name in ("wording", "blind")},
        **{name: json.loads((HERE / "heldout" / f"{name}.json").read_text(encoding="utf-8"))
           for name in ("fresh_results", "injection_results", "cross_validation", "configs_fresh3",
                        "engine_round2_fresh3", "typed_fresh4_labels_corrected", "typed_fresh4_labels_intended",
                        "typed_fresh4_pairs_labels", "engine_round2_fresh4_labels_corrected",
                        "engine_round2_fresh4_pairs_labels")},
        "new_model_use": spent,
        "rewrites": rewrites(),
        "median_case_seconds_as_recorded": {
            name: statistics.median(json.loads(p.read_text(encoding="utf-8"))["seconds"] for p in folder.glob("*.json"))
            for name, folder in (("submitted", before_root / "code" / "traces"), ("improved", after_dir / "traces"))},
    }
    (HERE / "results" / "comparison.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8",
                                                      newline="\n")
    charts(result)
    print(json.dumps(result, indent=1))


def charts(result: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    blue, orange, aqua, ink, muted, surface = "#2a78d6", "#eb6834", "#1baf7a", "#0b0b0b", "#52514e", "#fcfcfb"
    plt.rcParams.update({"font.size": 10, "figure.facecolor": surface, "axes.facecolor": surface,
                         "axes.edgecolor": "#c3c2b7", "text.color": ink, "axes.labelcolor": muted,
                         "xtick.color": muted, "ytick.color": muted, "axes.spines.top": False,
                         "axes.spines.right": False, "svg.fonttype": "none"})
    out = HERE / "figures"
    out.mkdir(exist_ok=True)

    def pairs(path, title, labels, series, note):
        figure, axis = plt.subplots(figsize=(8, 0.95 * len(labels) + 1.9), dpi=200)
        height = 0.68 / len(series)
        offsets = [(i - (len(series) - 1) / 2) * (height + 0.03) for i in range(len(series))]
        for offset, (name, values, colour) in zip(offsets, series):
            places = [i + offset for i in range(len(labels))]
            axis.barh(places, values, height, color=colour, label=name)
            for y, value in zip(places, values):
                axis.text(value + 1.2, y, f"{value:.1f}%" if value % 1 else f"{value:.0f}%", va="center", color=ink,
                          fontsize=9)
        axis.set_yticks(range(len(labels)), labels)
        axis.invert_yaxis()
        axis.set_xlim(0, 112)
        axis.set_xticks(range(0, 101, 25), [f"{v}%" for v in range(0, 101, 25)])
        axis.set_title(title, loc="left", fontsize=11, pad=30)
        axis.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.0), ncol=3, frameon=False)
        figure.text(0.01, 0.01, note, color=muted, fontsize=8)
        figure.tight_layout(rect=(0, 0.06, 1, 1))
        figure.savefig(out / path)
        plt.close(figure)

    previous = result["engine_round2_fresh4_labels_corrected"]["trials"]
    now = result["typed_fresh4_labels_corrected"]
    rules, recovered = now["rules"]["trials"], now["recovery"]["trials"]
    note = "Fourth set, written after the engine freeze; labels by the engine's author. Lower is better."

    def three(values):
        return [("Second-round engine", [values[0]], blue), ("Typed compiler", [values[1]], aqua),
                ("Compiler + Decision 1", [values[2]], orange)]

    pairs("silent_omission.png", "Must-stop sentence added, money still allocated",
          [f"Fourth held-out set\n({rules['must_stop']} trials)"],
          three([100 * previous["allocated_despite_requirement"] / previous["must_stop"],
                 100 * rules["unsafe_allocation"] / rules["must_stop"],
                 100 * recovered["unsafe_allocation"] / recovered["must_stop"]]), note)
    pairs("false_stops.png", "Acceptable request stopped for review",
          [f"Fourth held-out set\n({rules['must_complete']} trials)"],
          three([100 * previous["unnecessary_abstention"] / previous["must_complete"],
                 100 * rules["unnecessary_abstention"] / rules["must_complete"],
                 100 * recovered["unnecessary_abstention"] / recovered["must_complete"]]), note)
    first_look = (HERE / "heldout" / "unseen_campaigns_first_look.txt").read_text(encoding="utf-8")
    stopped, seen = (int(x) for x in re.search(r"stopped (\d+) of (\d+)", first_look).groups())
    pairs("campaign_review.png", "Unmodified request from an unfamiliar campaign stopped",
          ["Second round\n(5-fold by campaign)", "Third round\n(5-fold by campaign)",
           "Typed compiler\n(10 campaigns, first look)"],
          [("Requests stopped", [40.4, 94.0, 100 * stopped / seen], blue)],
          "Protocols differ: rounds 2 and 3 withheld known wording; the compiler was written from 20 campaigns.")
    by_id = {name: now[name]["trials"] for name in ("rules", "recovery")}
    assert by_id["rules"]["total"] == 626
    reworded = result["rewrites"]
    pairs("rewritten_requests.png", "Whole request reworded by another writer: stopped for review",
          [f"Fourth held-out set\n({reworded['requests']} requests)"],
          three([100 * reworded[k] / reworded["requests"] for k in ("round2", "rules", "recovery")]), note)
    inject = result["injection_results"]
    through = lambda d: 100 * (d["with_comma"][0] + d["without_comma"][0]) / (d["with_comma"][1] + d["without_comma"][1])
    pairs("clause_injection.png", "Restricting clause spliced into a known sentence, case still completes",
          ["Regression check"],
          [("Second round, first freeze", [through(inject["first_freeze"])], blue),
           ("Second round", [through(inject["current"])], aqua),
           ("Typed compiler", [through(inject["round4_rules_only"])], orange)],
          "12 clauses x 771 sentences, with and without a comma (18,504 trials). Lower is better.")
    mutation = json.loads((HERE / "results" / "mutation.json").read_text(encoding="utf-8"))
    faults = {k: v for k, v in mutation.items() if v["allocations_changed"]}
    total = sum(v["allocations_changed"] for v in faults.values())
    caught = [100 * sum(v[key] for v in faults.values()) / total
              for key in ("submitted_checker_flags", "independent_verifier_flags")]
    pairs("fault_detection.png", "Wrong allocations caused by injected faults that each checker flagged",
          [f"All faults\n({total} wrong rows)"],
          [("Submitted checker", [caught[0]], blue), ("New independent verifier", [caught[1]], orange)],
          "Faults injected downstream of the production integrity check. Higher is better.")
    items = list(TRACE_ITEMS)
    pairs("trace_completeness.png", "Cases whose trace records each item", items,
          [("Submitted traces", [result["submitted"]["trace_items_present_pct"][k] for k in items], blue),
           ("Improved traces", [result["improved"]["trace_items_present_pct"][k] for k in items], orange)],
          "500 cases each. Presence of the record only; it does not score its correctness.")


if __name__ == "__main__":
    main()
