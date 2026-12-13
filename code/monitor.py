"""Health check for a finished run. It needs no correct answers, so it can run on live requests.

    python code/monitor.py               # check the latest run, write evaluation/monitoring.md
    python code/monitor.py --self-test   # break the run in known ways and confirm each alarm goes off

Exit code: 0 healthy, 1 warnings, 2 stop. A scheduler can hold back the plans on 2.
"""

import argparse
import copy
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGES = ("interpret", "describe", "match", "look", "compare", "ideate", "review", "explain")
MIN_CASES = 3  # a rate needs at least this many cases behind it, so one odd request does not raise a warning

# (name, highest healthy rate, what to do). Set by hand with room above the submitted run. Tune them once there is live history.
STOP = [
    ("Requests without exactly one answer and one trace", "Rerun the missing cases before sending anything."),
    ("Plans where funded plus open money is not the budget", "Hold the plans. Check planner.py and the request file."),
    ("Funded ads that fail or lack the limit check", "Hold those plans. Check the secondary reports for the scope."),
    ("Answers that differ from their trace", "Hold the plans. The CSV was changed or mixed with another run."),
]
FLAG = "Requests with text that tries to instruct the agent"  # one case is enough to warn
WARN = [
    ("Requests no model read", 0.02, "Check the Gemini key, quota and status page. Patterns answered these."),
    ("Requests where the two readers split", 0.12, "Read ten split cases. New request wording may need a prompt change."),
    ("Signed conditions the models read past", 0.05, "Code enforced them. Add the missed wording to interpret.md."),
    ("Stated facts filled by pattern", 0.12, "Models are leaving out facts. Check the reply format and model version."),
    ("Chosen analysis could not run", 0.01, "Read the route step for the error. A record or fact is missing."),
    ("Requests handled by the general analysis", 0.15, "A new kind of request may have appeared. Consider a new handler."),
    (
        "Creative checks where the viewers and the description differ",
        0.20,
        "Look at the media. The description may miss a detail the placement asks for.",
    ),
    ("Creative checks with a missing model", 0.02, "Check media paths and the vision quota. These ads stay out until both checks exist."),
    ("Explanations where code restored a sentence", 0.25, "The model is dropping needed sentences. Review select_sentences.md."),
    ("Explanations left as the full rules draft", 0.02, "Check the explanation model. Answers are still safe, only longer."),
    ("Money left open", 0.30, "Check for late reports, or caps that were cut."),
    (FLAG, 0.0, "Read the flagged text and find out who wrote it. Plans ignore it."),
    ("Results not settled at the cutoff", 0.20, "Reports may be arriving late. Check the publishing feed."),
    (
        "Plans where the second AI chose other ads",
        0.15,
        "Have a person read those cases. The trace step second_opinion gives the AI's reason.",
    ),
    ("Plans without a second opinion", 0.02, "Check the Gemini key and quota. The plans stand, but nobody compared them."),
    (
        "Creative ideas no model wrote",
        0.10,
        "Read the refusals in agent/library/ideas.json, then check the quota and ideate.md. A plain line from the ad stood in.",
    ),
]
BUG = "Analyses that crashed on a code error"  # one case is enough to warn
WARN.append((BUG, 0.0, "Read code_error in the route step, fix the line it names and rerun. A simpler analysis answered these."))
COST = ("Model cost per request at list price", 0.003, "Check for repeated calls and lost cache in agent/library.")


def load(out, dataset, requests, traces):
    read = lambda p: list(csv.DictReader(open(p, encoding="utf8", newline="")))
    calls = json.loads((HERE / "agent" / "library" / "model_calls.json").read_text(encoding="utf8"))
    return {
        "rows": read(out),
        "reqs": read(Path(dataset) / requests),
        "calls": [c for c in calls if c["run"] == requests and c["stage"] in STAGES],
        "traces": {
            p.stem: [json.loads(x) for x in p.read_text(encoding="utf8").splitlines()] for p in sorted(Path(traces).glob("case_*.jsonl"))
        },
    }


def measure(run):
    """{name: (bad, total, example case IDs)} for every check."""
    m = {}

    def note(name, bad, total):
        m[name] = (len(bad), total, sorted(set(bad))[:5])

    rows, reqs, traces = run["rows"], {r["case_id"]: r for r in run["reqs"]}, run["traces"]
    ids = [r["case_id"] for r in rows]
    everyone = set(ids) | set(reqs) | set(traces)
    note(STOP[0][0], [c for c in everyone if ids.count(c) != 1 or c not in reqs or c not in traces], len(reqs))
    budget, limit, differ, budget_total, left, results, unsettled = [], [], [], 0.0, 0.0, 0, []
    for r in rows:
        c, al = r["case_id"], json.loads(r["allocations_json"])
        if c not in reqs:
            continue
        total, left_open = float(reqs[c]["budget_usd"]), float(r["unallocated_budget_usd"])
        spent = [float(a["allocation_usd"]) for a in al]
        if abs(sum(spent) + left_open - total) > 0.005 or min(spent + [left_open]) < 0:
            budget.append(c)
        budget_total += total
        left += left_open
        ok = {}
        for d in json.loads(r["decision_metrics_json"]):
            ok[d["ad_variant_id"], d["scope"]["scope_id"]] = d["secondary"]["meets_limit"]
            results += 1
            if "pending" in (d["primary"]["status"], d["secondary"]["status"]) or "partial_window" in (
                d["primary"]["status"],
                d["secondary"]["status"],
            ):
                unsettled.append(c)
        limit += [c for a in al if ok.get((a["ad_variant_id"], a["scope"]["scope_id"])) is not True]
        last = traces.get(c, [{}])[-1]
        if c in traces and (
            last.get("allocations") != al
            or last.get("rationale") != r["rationale"]
            or float(last.get("unallocated_budget_usd", -1)) != left_open
        ):
            differ.append(c)
    for (name, _), bad in zip(STOP[1:], (budget, limit, differ)):
        note(name, bad, len(rows))
    bad = {name: [] for name, _, _ in WARN}
    w = [name for name, _, _ in WARN]
    flagged = []
    looks = ideas = 0
    for c, steps in traces.items():
        for s in steps:
            if s.get("check") == "route":
                for name, hit in (
                    (w[0], not any(k.startswith(("gemini", "gemma")) for k in s["votes"])),
                    (w[1], any("referee" in k for k in s["votes"])),
                    (w[2], s.get("signed_condition_enforced")),
                    (w[3], s.get("facts_filled_by_pattern")),
                    (w[4], s.get("could_not_run")),
                    (BUG, s.get("code_error")),
                ):
                    if hit:
                        bad[name].append(c)
            elif s.get("check") in ("placement_requirement", "placement_cue"):
                looks += 1
                if "checks_agree" not in s:
                    bad[w[7]].append(c)
                elif s["checks_agree"] is False:
                    bad[w[6]].append(c)
            elif "idea_by" in s:
                ideas += 1
                if s["idea_by"] == "stand-in":
                    bad[w[15]].append(c)
            elif s["step"] == "flag":
                flagged.append(c)
            elif s["step"] == "second_opinion":
                for name, hit in ((w[13], s.get("person_should_read")), (w[14], s["verdict"] == "none")):
                    if hit:
                        bad[name].append(c)
            elif s["step"] == "explain":
                if s.get("restored"):
                    bad[w[8]].append(c)
                if s["source"] == "rules":
                    bad[w[9]].append(c)
            elif s["step"] == "answer" and s["kind"] == "general":
                bad[w[5]].append(c)
    for name in w[:10] + w[13:]:
        note(name, bad[name], looks if name in (w[6], w[7]) else ideas if name == w[15] else len(traces))
    m[w[10]] = (round(left, 2), round(budget_total, 2), [])
    note(FLAG, sorted(set(flagged)), len(traces))
    note(w[12], unsettled, results)
    price = json.loads((HERE / "agent" / "library" / "prices.json").read_text(encoding="utf8"))
    cost, unknown = 0.0, set()
    for k in run["calls"]:
        if k["model"] not in price:
            unknown.add(k["model"])
            continue
        i, o = price[k["model"]]
        cost += (k["input_tokens"] * i + (k["output_tokens"] + k["thinking_tokens"]) * o) / 1e6
    m[COST[0]] = (round(cost, 4), len(reqs), [f"no price for {u}" for u in sorted(unknown)])
    return m


def judge(m):
    """[(status, name, value, limit, examples, action)]"""
    out = []
    for name, act in STOP:
        n, total, ex = m[name]
        out.append(("STOP" if n else "ok", name, f"{n} of {total}", "0", ex, act))
    for name, top, act in WARN:
        n, total, ex = m[name]
        rate, money = n / total if total else 0.0, name == "Money left open"
        warn = rate > top and (money or name in (FLAG, BUG) or n >= MIN_CASES)
        out.append(
            (
                "WARN" if warn else "ok",
                name,
                f"{'$' if money else ''}{n:g} of {'$' if money else ''}{total:g} ({100 * rate:.1f}%)",
                f"{100 * top:g}%",
                ex,
                act,
            )
        )
    cost, n, unknown = m[COST[0]]
    each = cost / n if n else 0.0
    out.append(("WARN" if each > COST[1] or unknown else "ok", COST[0], f"${each:.5f}", f"${COST[1]}", unknown, COST[2]))
    return out


def level(rows):
    return 2 if any(r[0] == "STOP" for r in rows) else 1 if any(r[0] == "WARN" for r in rows) else 0


def report(rows, requests):
    word = {0: "Healthy", 1: "Warnings", 2: "Stop, do not send these plans"}[level(rows)]
    md = [
        "# Run monitoring",
        "",
        f"Run: `{requests}`. Status: **{word}**.",
        "",
        "Written by `monitor.py` from the output, the traces and the model call log. It shows whether the agent is working normally. It does not show whether the answers are right, which is the evaluator's job.",
        "",
        "| Status | Signal | This run | Alarm above | Examples |",
        "| --- | --- | --- | --- | --- |",
    ]
    md += [f"| {s} | {n} | {v} | {t} | {', '.join(ex)} |" for s, n, v, t, ex, _ in rows]
    md += ["", "## What to do when an alarm goes off", "", "| Signal | Action |", "| --- | --- |"] + [
        f"| {n} | {a} |" for _, n, _, _, _, a in rows
    ]
    return "\n".join(md + ["", "The limits were set by hand from one run of 500 requests. There is no live history behind them yet.", ""])


def faults():
    """(alarm expected, function that breaks a run)"""

    def route(change):
        def f(run):
            for t in list(run["traces"].values())[:150]:
                change(next(s for s in t if s.get("check") == "route"))

        return f

    def steps(pick, change):
        def f(run):
            for t in run["traces"].values():
                for s in t:
                    if pick(s):
                        change(s)

        return f

    def first_funded(run):
        return next(r for r in run["rows"] if json.loads(r["allocations_json"]))

    def overspend(run):
        r = first_funded(run)
        al = json.loads(r["allocations_json"])
        al[0]["allocation_usd"] += 50
        r["allocations_json"] = json.dumps(al)

    def fail_limit(run):
        r = first_funded(run)
        d = json.loads(r["decision_metrics_json"])
        for x in d:
            x["secondary"]["meets_limit"] = False
        r["decision_metrics_json"] = json.dumps(d)

    def late(run):
        for r in run["rows"][:250]:
            d = json.loads(r["decision_metrics_json"])
            for x in d:
                x["secondary"]["status"] = "pending"
            r["decision_metrics_json"] = json.dumps(d)

    def hold_money(run):
        for r in run["rows"]:
            r["allocations_json"], r["unallocated_budget_usd"] = "[]", next(
                q["budget_usd"] for q in run["reqs"] if q["case_id"] == r["case_id"]
            )

    look = lambda s: s.get("check") in ("placement_requirement", "placement_cue")
    w = [x[0] for x in WARN]
    return [
        (STOP[0][0], lambda run: run["rows"].pop()),
        (STOP[0][0], lambda run: run["rows"].append(run["rows"][0])),
        (STOP[1][0], overspend),
        (STOP[2][0], fail_limit),
        (STOP[3][0], lambda run: run["rows"][0].update(rationale="Edited by hand.")),
        (w[0], route(lambda s: s.update(votes={"patterns": s["intent"]}))),
        (w[1], route(lambda s: s["votes"].update({"x (referee)": s["intent"]}))),
        (w[2], route(lambda s: s.update(signed_condition_enforced="priced_test"))),
        (w[3], route(lambda s: s.update(facts_filled_by_pattern=["required_cue"]))),
        (w[4], route(lambda s: s.update(could_not_run=["breakdown (KeyError)"]))),
        (
            BUG,
            lambda run: next(s for s in next(iter(run["traces"].values())) if s.get("check") == "route").update(
                code_error=["breakdown: TypeError"]
            ),
        ),
        (w[5], steps(lambda s: s["step"] == "answer", lambda s: s.update(kind="general"))),
        (w[6], steps(look, lambda s: s.update(checks_agree=False))),
        (w[7], steps(look, lambda s: s.pop("checks_agree", None))),
        (w[8], steps(lambda s: s["step"] == "explain", lambda s: s.update(restored=[1]))),
        (w[9], steps(lambda s: s["step"] == "explain", lambda s: s.update(source="rules"))),
        (w[10], hold_money),
        (FLAG, lambda run: next(iter(run["traces"].values())).insert(1, {"step": "flag", "check": "hostile_text"})),
        (w[12], late),
        (w[13], steps(lambda s: s["step"] == "second_opinion", lambda s: s.update(person_should_read=True))),
        (w[14], steps(lambda s: s["step"] == "second_opinion", lambda s: s.update(verdict="none"))),
        (w[15], steps(lambda s: "idea_by" in s, lambda s: s.update(idea_by="stand-in"))),
        (COST[0], lambda run: run["calls"].extend(run["calls"] * 4)),
        (COST[0], lambda run: run["calls"].append({**run["calls"][0], "model": "unknown-model"})),
    ]


def self_test(run):
    if level(judge(measure(run))):
        print("The run already has alarms, so the self-test needs a healthy one.")
        return 1
    missed = 0
    for name, broken in faults():
        bad = copy.deepcopy(run)
        broken(bad)
        hit = next(r for r in judge(measure(bad)) if r[1] == name)[0] != "ok"
        missed += not hit
        print("ok    " if hit else "MISSED", name)
    print(f"{len(faults()) - missed}/{len(faults())} broken runs raised the right alarm")
    return int(missed > 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=str(HERE.parent / "dataset"))
    ap.add_argument("--requests", default="marketing_requests.csv")
    ap.add_argument("--out", default=str(HERE.parent / "output.csv"))
    ap.add_argument("--traces", default=str(HERE / "traces"))
    ap.add_argument("--report", default=str(HERE / "evaluation" / "monitoring.md"))
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    run = load(a.out, a.dataset, a.requests, a.traces)
    if a.self_test:
        sys.exit(self_test(run))
    rows = judge(measure(run))
    Path(a.report).write_text(report(rows, a.requests), encoding="utf8", newline="\n")
    for s, n, v, t, ex, act in rows:
        print(f"{s:<5}{n}: {v}, alarm above {t}" + (f"\n     {', '.join(ex)}. {act}" if s != "ok" else ""))
    sys.exit(level(rows))


if __name__ == "__main__":
    main()
