"""Model judge. A Gemini model that did not choose the wording grades every explanation against the client's question.

    python code/evaluation/judge.py          # needs GEMINI_API_KEY for cases that have no saved grade

Every batch hides damaged explanations among the real ones. The share the judge marks down shows how far to trust it.
It uses the agent's Gemini client for transport only. Grades are saved in judge_results.json and added to evaluation.md by main.py.
"""

import argparse
import csv
import hashlib
import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from agent import llm  # noqa: E402

PROMPT = (HERE / "prompts" / "judge.md").read_text(encoding="utf8")
STORE = HERE / "judge_results.json"
JUDGES = ["gemini-3.1-flash-lite"]
BATCH, PLANTS = 20, 2
S, I = {"type": "STRING"}, {"type": "INTEGER"}
SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "required": ["id", "answers", "supported", "clear", "problem"],
        "properties": {"id": S, "answers": I, "supported": I, "clear": I, "problem": S},
    },
}


def facts(row, req):
    """A fact sheet built from the other columns of the row, not from the explanation."""
    out = [
        f"Budget ${float(req['budget_usd']):g}. Limit: {req['secondary_metric']} {req['secondary_operator']} {float(req['secondary_limit_pct']):g}%. Goal: {req['objective']}."
    ]
    al = json.loads(row["allocations_json"])
    out.append(
        "Funded: "
        + ("; ".join(f"{a['ad_variant_id']} ${a['allocation_usd']:g}" for a in al) or "nothing")
        + f". Left open ${float(row['unallocated_budget_usd']):g}."
    )
    for m in json.loads(row["decision_metrics_json"]):
        s, p = m["secondary"], m["primary"]
        out.append(
            f"{m['ad_variant_id']}: spend ${m['spend_usd']}, outcomes {m['qualifying_outcomes']}, {p['name']} {p['value']} ({p['status']}), {s['name']} {s['value']}% ({s['numerator']} of {s['denominator']}, {s['status']}), meets limit: {s['meets_limit']}"
        )
    out += [
        f"Creative idea in the plan: {c['ad_variant_id']}, {c['element']}: {c['proposed_change']}"
        for c in json.loads(row["creative_recommendations_json"])
    ]
    for c in json.loads(row["comparisons_json"]):
        out.append(
            f"Finished test: {c['finding']}"
            if c.get("finding")
            else f"Test proposed in the plan: {' vs '.join(c['arms'])}. {c.get('decision_rule') or ''}"
        )
    out += [f"Record {e['source_id']}: {e['detail']}" for e in json.loads(row["evidence_refs_json"])]
    return out


def damage(row, rows, rng):
    """One plausible mistake: swap the funded ad, change a cost, or use another case's explanation."""
    t = row["rationale"]
    kind = rng.choice(["wrong ad", "wrong number", "wrong case"])
    if kind == "wrong ad":
        ads = sorted({m["ad_variant_id"] for m in json.loads(row["decision_metrics_json"])})
        a = re.search(r"ad_\d+", t)
        other = [x for x in ads if a and x != a[0]]
        if other:
            return kind, re.sub(rf"(?i)\b{a[0]}\b", other[0], t)
    if kind != "wrong case":
        new = re.sub(r"at \$([\d.]+) each", lambda m: f"at ${float(m[1]) * 2.5:.2f} each", t, count=1)
        if new != t:
            return "wrong number", new
    return "wrong case", rng.choice([r for r in rows if r["case_id"] != row["case_id"]])["rationale"]


def key_of(item):
    return hashlib.sha256(
        (PROMPT + json.dumps({k: v for k, v in item.items() if k != "id"}, ensure_ascii=False, sort_keys=True)).encode()
    ).hexdigest()[:20]


def build(rows, reqs):
    """Real items, then planted ones. Planted IDs look the same as real ones to the judge."""
    rng = random.Random(26)
    real = [
        {"id": "", "question": reqs[r["case_id"]]["question"], "facts": facts(r, reqs[r["case_id"]]), "explanation": r["rationale"]}
        for r in rows
    ]
    meta = [(r["case_id"], None) for r in rows]
    batches = []
    for b in range(0, len(real), BATCH):
        part = list(zip(real[b : b + BATCH], meta[b : b + BATCH]))
        for r in rng.sample(rows[b : b + BATCH], min(PLANTS, len(part))):
            kind, text = damage(r, rows, rng)
            part.append(
                (
                    {"id": "", "question": reqs[r["case_id"]]["question"], "facts": facts(r, reqs[r["case_id"]]), "explanation": text},
                    (r["case_id"], kind),
                )
            )
        rng.shuffle(part)
        for n, (item, _) in enumerate(part, 1):
            item["id"] = f"item_{n:02d}"
        batches.append(part)
    return batches


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=str(HERE.parent.parent / "dataset"))
    ap.add_argument("--out", default=str(HERE.parent.parent / "output.csv"))
    ap.add_argument("--requests", default="marketing_requests.csv")
    ap.add_argument("--batches", type=int, help="stop after this many batches")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.out, encoding="utf8", newline="")))
    reqs = {r["case_id"]: r for r in csv.DictReader(open(Path(a.dataset) / a.requests, encoding="utf8", newline=""))}
    saved, client = llm.load(STORE, {}), llm.Client()
    batches, results = build(rows, reqs), []
    for n, part in enumerate(batches[: a.batches], 1):
        todo = [(i, m) for i, m in part if key_of(i) not in saved]
        if todo:
            try:
                got, model, no = client.ask(
                    "judge",
                    a.requests,
                    JUDGES,
                    PROMPT,
                    [{"text": json.dumps([i for i, _ in todo], ensure_ascii=False)}],
                    SCHEMA,
                    len(todo),
                    "low",
                )
            except llm.Unavailable as e:
                print(f"  {e}")
                break
            by = {g.get("id"): g for g in got}
            for i, _ in todo:
                g = by.get(i["id"])
                if g:
                    saved[key_of(i)] = {
                        **{k: max(0, min(2, int(g[k]))) for k in ("answers", "supported", "clear")},
                        "problem": g["problem"],
                        "model": model,
                        "call": no,
                    }
            llm.dump(STORE, saved)
            print(f"  judge {n}/{len(batches)} batches")
    for part in batches:
        for i, (case, planted) in part:
            if key_of(i) in saved:
                results.append({"case_id": case, "planted": planted, **saved[key_of(i)]})
    real, bad = [r for r in results if not r["planted"]], [r for r in results if r["planted"]]
    caught = [r for r in bad if min(r["answers"], r["supported"]) < 2]
    print(
        f"graded {len(real)}/{len(rows)}; full marks {sum(r['answers'] + r['supported'] + r['clear'] == 6 for r in real)}; planted caught {len(caught)}/{len(bad)}"
    )
    llm.dump(HERE / "judge_summary.json", {"requests": a.requests, "real": real, "planted": bad})


if __name__ == "__main__":
    main()
