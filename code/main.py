"""Run the campaign agent over every request and write output.csv plus one trace per case.

    python code/main.py                      # 500 scored requests -> output.csv and code/traces/
    python code/main.py --requests sample_marketing_requests.csv --out sample_run.csv --traces sample_traces
    python code/main.py --case case_107      # print one decision
    python code/main.py --fresh              # ignore saved model replies and ask Gemini again (needs GEMINI_API_KEY)
    python code/main.py --no-models          # patterns stand in for the models, and ads that need a visual check stay out

Stages: gather evidence, interpret the request, view the creative, write ideas, decide, get a second opinion, explain.
"""

import argparse
import csv
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from agent import analyses, creative, describe, explain, guard, ideate, interpret, llm, patterns, review, vision, writer  # noqa: E402
from agent.analyses.outlook import change_line  # noqa: E402
from agent.data import CaseTools, Store  # noqa: E402
from agent.evidence import build_lines  # noqa: E402


class Case:
    """One request moving through the stages: evidence, interpretation, creative checks, decision."""

    def __init__(self, store, req):
        self.req = req
        self.trace = [
            {
                "step": "request",
                **{
                    k: req[k]
                    for k in (
                        "case_id",
                        "campaign_id",
                        "question",
                        "as_of",
                        "decision_deadline",
                        "budget_usd",
                        "objective",
                        "success_event",
                        "secondary_metric",
                        "secondary_operator",
                        "secondary_limit_pct",
                    )
                },
            }
        ]
        self.tools = CaseTools(store, req, self.trace)
        self.tools.brief()
        self.scopes, self.lines = build_lines(self.tools, req, self.trace)
        for ln in self.lines:
            ln.settle(self.tools, req)
            self.trace.append(
                {
                    "step": "reconstruct",
                    "ad_id": ln.ad_id,
                    "scope_id": ln.sid,
                    "eligible": bool(ln.scope["eligible"]),
                    "spend_usd": writer.r2(ln.spend),
                    "qualifying_outcomes": ln.outcomes,
                    "outcome_status": ln.primary_status,
                    "cost_per_outcome": writer.r2(ln.cpo),
                    "net_value": writer.r2(ln.net),
                    "secondary": [ln.num, ln.den, writer.r2(ln.rate)],
                    "meets_limit": ln.ok,
                }
            )
        mark = len(self.trace)
        probe = self.plan()
        self.item = interpret.make_item(probe, analyses.analyzed(probe))
        del self.trace[mark:]  # the probe only gathers context
        self.reading, self.looks = patterns.read(self.item), {}
        self.matches, self.picks, self.unsettled = (
            {},
            {},
            [],
        )  # second reading of each requirement, side-by-side answers, and the cases that need one
        self.ideas, self.wanted = {}, []  # ideas the models wrote, and the ones this case still needs
        texts = [("question", req["question"])] + [
            ("signed note", n) for n in sorted({ln.limit["reason"] for ln in self.lines if ln.limit and ln.limit["reason"]})
        ]
        texts += sorted({(f"copy of {ln.ad_id}", ln.ad["ad_copy"] or "") for ln in self.lines})
        for where, text in texts:
            if guard.hostile(text):
                self.trace.append({"step": "flag", "check": "hostile_text", "where": where, "text": guard.hostile(text)})

    def plan(self):
        p = analyses.Plan(self.req, self.tools, self.scopes, self.lines, self.trace)
        p.looks, p.reads, p.pick, p.idea = self.look, self.read, self.compare, self.idea
        return p

    def checks(self):
        mark = len(self.trace)
        p = self.plan()
        p.ask = self.reading["facts"]
        out = [vision.make_check(*c) for c in analyses.looks_needed(p, self.reading["intents"][0])]
        del self.trace[mark:]
        return out

    def look(self, ad, requirement, window=None, rivals=()):
        s = self.looks.get(vision.make_check(ad, requirement, window, rivals)["id"])
        v = vision.Viewer.verdict(s)
        if v is None:
            return None
        used = [s[k] for k in ("referee", "a", "b") if k in s and s[k]["meets"] == v]
        return {
            "meets": v,
            "seen": used[0]["seen"],
            "by": [u["model"] for u in used],
            "votes": {s[k]["model"] + (" (referee)" if k == "referee" else ""): s[k]["meets"] for k in ("a", "b", "referee") if k in s},
        }

    def read(self, ad, requirement, window=None, rivals=()):
        return self.matches.get(vision.make_check(ad, requirement, window, rivals)["id"])

    def compare(self, ads, requirement, one):
        k, item = describe.Comparer.make(ads, requirement, one)
        if k not in self.picks:
            self.unsettled.append((k, item))
        return self.picks.get(k)

    def idea(self, mode, ad, **kw):
        item = ideate.make_item(self.plan(), mode, ad, **kw)
        g = self.ideas.get(ideate.key_of(item))
        if g is None:
            self.wanted.append((item, [m for a in kw.get("peers", ()) for m in (a["media_path"] or "").split("\n") if m]))
        return g or ideate.stand_in(item)

    def trial(self):
        """A trial run of the decision that only collects what it would still ask the models for."""
        mark = len(self.trace)
        self.unsettled, self.wanted = [], []
        analyses.run(self.plan, self.reading, {})
        del self.trace[mark:]
        return self

    def inspected(self):
        """What the models saw in each ad that could be funded, for the trace."""
        for ln in self.lines:
            f = creative.facts(ln.ad, creative.served_window(ln)) if ln.scope["eligible"] == 1 else None
            if f and "by" in f:
                self.trace.append(
                    {
                        "step": "inspect_creative",
                        "ad_id": ln.ad_id,
                        "scope_id": ln.sid,
                        "shows": f["summary"],
                        "printed_address": f.get("printed_address"),
                        "by": f["by"],
                        "call": f["call"],
                    }
                )

    def decide(self):
        self.inspected()
        plan = analyses.run(self.plan, self.reading, {k: self.item[k] for k in ("question", "notes", "tests")})
        row = writer.row(plan)
        plan.change_line = change_line(plan)
        self.trace.append({"step": "draft", "kind": plan.kind, "rationale": row["rationale"]})
        return row, self.trace, plan


def solve(store, reqs, tag, client=None, fresh=False, log=print):
    """Every stage for a list of requests. Without a client, patterns stand in for the models, and ads that need a visual check stay out."""
    cases = [Case(store, r) for r in reqs]
    if client:
        got = interpret.Interpreter(client, fresh).run([c.item for c in cases], tag)
        for c in cases:
            c.reading = got[c.req["case_id"]] or c.reading
        checks = {c.req["case_id"]: c.checks() for c in cases}
        asked = list({x["id"]: x for v in checks.values() for x in v}.values())
        campaigns = {r["campaign_id"] for r in reqs}
        media = [(a, None) for a in store.ads.values() if a["campaign_id"] in campaigns or a["ad_source"] == "peer"]
        describe.Describer(client, store.root, fresh).run(
            media + [(store.ads[x["ad_id"]], tuple(x["window_ms"])) for x in asked if x["window_ms"]], tag
        )
        matches = describe.Matcher(client, fresh).run(asked, store.ads, tag)
        seen = vision.Viewer(client, store.root, fresh).run(asked, tag, lambda c: matches.get(c["id"], {}).get("meets"))
        for c in cases:
            c.looks = {x["id"]: seen[x["id"]] for x in checks[c.req["case_id"]]}
            c.matches = matches
        picks = describe.Comparer(client, store.root, fresh).run([w for c in cases for w in c.trial().unsettled], tag)
        for c in cases:
            c.picks = picks
        ideas = ideate.Ideas(client, store.root, fresh).run([w for c in cases for w in c.trial().wanted], tag)
        for c in cases:
            c.ideas = ideas
    return [c.decide() for c in cases]


def finish(row, trace, plan, rec):
    """Model stage: use the sentences Gemini chose, or keep the whole draft, and close the trace."""
    if rec["source"] != "rules":
        row["rationale"] = rec["rationale"]
    if plan.change_line:
        row["rationale"] += " " + plan.change_line
    if plan.idea_line:
        row["rationale"] += " " + plan.idea_line
    trace.append({"step": "explain", **{k: rec[k] for k in ("source", "call", "attempt", "keep", "restored", "reason") if k in rec}})
    trace.append(
        {
            "step": "answer",
            "kind": plan.kind,
            "allocations": json.loads(row["allocations_json"]),
            "unallocated_budget_usd": row["unallocated_budget_usd"],
            "rationale": row["rationale"],
        }
    )


def write_csv(path, rows):
    with open(path, "w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, writer.HEADER, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


# USD per million tokens (input, output), paid tier, from https://aistudio.google.com/docs/pricing on 2026-12-13. Output includes thinking tokens.
PRICE = json.loads((HERE / "agent" / "library" / "prices.json").read_text(encoding="utf8"))
STAGES = {
    "interpret": "Interpret the request",
    "describe": "Describe the media",
    "match": "Check the description against the requirement",
    "look": "View the creative",
    "compare": "Compare ads side by side",
    "ideate": "Write the creative ideas",
    "review": "Second opinion on the plan",
    "explain": "Choose explanation sentences",
    "judge": "Grade the explanations (evaluator)",
}


def tally(calls):
    out = {}
    for c in calls:
        u = out.setdefault((c["stage"], c["model"]), [0, 0, 0, 0, 0.0])
        pi, po = PRICE[c["model"]]
        for i, v in enumerate(
            (
                1,
                c["input_tokens"],
                c["output_tokens"],
                c["thinking_tokens"],
                (c["input_tokens"] * pi + (c["output_tokens"] + c["thinking_tokens"]) * po) / 1e6,
            )
        ):
            u[i] += v
    return out


def usage_report(s, calls):
    n, t = s["requests"], tally(calls)
    line = lambda name, u: f"| {name} | {u[0]} | {u[1]:,} | {u[2]:,} | {u[3]:,} | ${u[4]:.4f} |"
    add = lambda us: [sum(x) for x in zip(*us)] or [0, 0, 0, 0, 0.0]
    head = "Calls | Input tokens | Output tokens | Thinking tokens | Cost at list price |\n| --- | --- | --- | --- | --- | --- |"
    agent = add([u for (g, _), u in t.items() if g != "judge"])
    judge = add([u for (g, _), u in t.items() if g == "judge"])
    tot = add([agent, judge])
    models = "\n".join(line(f"Google {m}", add([u for (_, k), u in t.items() if k == m])) for m in sorted({k for _, k in t}))
    stages = "\n".join(line(STAGES[g], add([u for (k, _), u in t.items() if k == g])) for g in STAGES if any(k == g for k, _ in t))
    tokens = lambda u: sum(u[1:4])
    return f"""# Token usage and cost

This covers the full run that produced the submitted `output.csv` (SHA-256 `{s['output_sha256']}`) and the model judge that graded it.

## By model

| Provider and model | {head}
{models}
{line('**Total**', tot)}

## By stage

| Stage | {head}
{stages}

## Totals

| | Agent | Agent and judge |
| --- | --- | --- |
| Requests | {n} | {n} |
| Model calls | {agent[0]} | {tot[0]} |
| Total tokens | {tokens(agent):,} | {tokens(tot):,} |
| Average tokens per request | {tokens(agent) / n:,.0f} | {tokens(tot) / n:,.0f} |
| Estimated total cost | ${agent[4]:.4f} | ${tot[4]:.4f} |
| Estimated cost per request | ${agent[4] / n:.6f} | ${tot[4] / n:.6f} |

Local data lookups: {s['tool_calls']:,} ({s['tool_calls'] / n:.1f} per request).

The run used Google's free tier, which does not charge. The cost column shows what the same tokens would cost at the paid price on 2026-12-13, with thinking tokens charged as output.

Token counts are the ones the Gemini API returned, including second tries. Timed-out or refused requests return no count and are not included. `agent/library/model_calls.json` lists every call. A rerun reads the saved replies and makes no new calls, so this report keeps the counts from the run that created them.

## What kept tokens low

- Requests are grouped: {interpret.BATCH} per call to interpret, {review.BATCH} per call for a second opinion, {explain.BATCH} per call to choose sentences.
- A creative is described once per served clip, and each verdict is reused for every case with the same requirement.
- Metrics, caps and allocations are computed in code. The second opinion gets finished metrics, not raw records.

## Development use is separate

A coding agent, Claude Code with `claude-opus-5-5`, wrote the code and the answer key in `evaluation/reference/`, which the agent never reads. Gemini was also called on the sample requests, in prompt trials and in the attack test. None of that is counted above. The calls that were logged are in `model_calls.json` under other run names.
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=str(HERE.parent / "dataset"))
    ap.add_argument("--requests", default="marketing_requests.csv")
    ap.add_argument("--out", default=str(HERE.parent / "output.csv"))
    ap.add_argument("--traces", default=str(HERE / "traces"))
    ap.add_argument("--case")
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--no-models", action="store_true")
    a = ap.parse_args()
    store = Store(a.dataset)
    reqs = [r for r in store.requests(a.requests) if a.case in (None, r["case_id"])]
    t0 = time.perf_counter()
    client = None if a.no_models else llm.Client()
    done = solve(store, reqs, a.requests, client, a.fresh)
    recs = {p.req["case_id"]: {"source": "rules", "reason": "--no-models"} for _, _, p in done}
    if client:
        second = review.Reviewer(client, a.fresh).run([review.make_item(p, t) for _, t, p in done], a.requests)
        for row, trace, plan in done:
            trace.append(
                review.compare(plan, second[row["case_id"]]) if row["case_id"] in second else {"step": "second_opinion", "verdict": "none"}
            )
        recs = explain.Explainer(client, a.fresh).run([explain.make_item(p, row["rationale"]) for row, _, p in done], a.requests)
    for row, trace, plan in done:
        finish(row, trace, plan, recs[row["case_id"]])
    if a.case:
        for k, v in done[0][0].items():
            print(f"{k}: {v}")
        return
    tdir = Path(a.traces)
    tdir.mkdir(parents=True, exist_ok=True)
    kinds, lookups, refereed, looks, second = {}, 0, 0, {}, {}
    for row, trace, plan in done:
        kinds[plan.kind] = kinds.get(plan.kind, 0) + 1
        lookups += sum(1 for s in trace if s["step"] == "tool")
        refereed += any("referee" in v for s in trace if s.get("check") == "route" for v in s["votes"])
        for s in trace:
            if s["step"] == "second_opinion":
                second[s["verdict"]] = second.get(s["verdict"], 0) + 1
            if s.get("check") in ("placement_requirement", "placement_cue"):
                k = s["decided_by"]
                looks[k] = looks.get(k, 0) + 1
        with open(tdir / f"{row['case_id']}.jsonl", "w", encoding="utf8", newline="\n") as f:
            for i, s in enumerate(trace, 1):
                f.write(json.dumps({"n": i, **s}, ensure_ascii=False) + "\n")
    write_csv(a.out, [row for row, _, _ in done])
    used = [c for c in client.calls if c["run"] == a.requests] if client else []
    by = [(r["source"] != "rules", r.get("attempt")) for r in recs.values()]
    summary = {
        "requests": len(done),
        "request_kinds": kinds,
        "tool_calls": lookups,
        "intents_refereed": refereed,
        "creative_checks_decided_by": looks,
        "second_opinions": second,
        "explanations": {
            "first_try": by.count((True, 1)),
            "second_try": by.count((True, 2)),
            "rules": sum(1 for ok, _ in by if not ok),
            "restored": sum(bool(r.get("restored")) for r in recs.values()),
        },
        "model_calls": len(used),
        "wall_seconds": round(time.perf_counter() - t0, 2),
        "output_sha256": hashlib.sha256(Path(a.out).read_bytes()).hexdigest(),
    }
    (tdir / "run_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf8", newline="\n")
    if a.requests == "marketing_requests.csv" and Path(a.out).name == "output.csv":
        (HERE / "evaluation" / "usage_report.md").write_text(usage_report(summary, used), encoding="utf8", newline="\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
