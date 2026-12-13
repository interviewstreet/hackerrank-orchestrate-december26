"""The model part of evaluation.md: how the models compare with each other, and what the judge found."""

import collections
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def share(a, b):
    return f"{a}/{b} ({100 * a / b:.1f}%)" if b else "none"


def steps(traces, name):
    for case, t in traces.items():
        for s in t:
            if s.get("check") == name:
                yield case, s


def section(traces, catalog):
    """`traces` is {case_id: trace}. The vote details come from the traces, so they describe the submitted run."""
    md = [
        "## Model comparison",
        "",
        "### Reading the request",
        "",
        "Two models read every request on their own. A third reads the ones they split on. The last column compares each model with the pattern reader, which was written by hand from the request wording. It is a reference and not ground truth.",
        "",
        "| Model | Requests read | Chose the intent that was used | Same as the pattern reader |",
        "| --- | --- | --- | --- |",
    ]
    import sys

    sys.path.insert(0, str(HERE.parent))
    from agent import patterns
    from reference import creative_key

    read, used, same, split, failed, filled, differ = collections.Counter(), collections.Counter(), collections.Counter(), 0, [], 0, []
    for case, s in steps(traces, "route"):
        ref = patterns.read(s["context"])["intents"][0] if "context" in s else None
        for m, v in s["votes"].items():
            read[m] += 1
            used[m] += v == s["intent"]
            same[m] += v == ref
        split += any("referee" in m for m in s["votes"])
        filled += bool(s.get("facts_filled_by_pattern"))
        if s.get("could_not_run"):
            failed.append(case)
        if ref and ref != s["intent"]:
            differ.append(f"{case} ({ref} → {s['intent']})")
    md += [f"| {m} | {n} | {share(used[m], n)} | {share(same[m], n)} |" for m, n in sorted(read.items(), key=lambda x: -x[1])]
    forced = [f"{case} ({s['signed_condition_enforced']})" for case, s in steps(traces, "route") if s.get("signed_condition_enforced")]
    md += [
        "",
        f"The two readers split on {split} of {len(traces)} requests. The intent used differs from the pattern reader in {len(differ)}"
        + (": " + ", ".join(differ) if differ else "")
        + ".",
        f"In {len(forced)} cases the models read past a signed condition, and code enforced it"
        + (": " + ", ".join(forced) if forced else "")
        + ".",
        f"A needed fact was missing from every reading and filled by pattern in {filled} cases. The first choice could not run in {len(failed)}"
        + (f" ({', '.join(failed)}), where the next reading or the general analysis was used." if failed else "."),
    ]
    looks = [(c, s) for n in ("placement_requirement", "placement_cue") for c, s in steps(traces, n)]
    seen = [(c, s) for c, s in looks if "checks_agree" in s]
    ads, right, total, wrong = {a["ad_id"]: a for a in catalog}, collections.Counter(), collections.Counter(), []
    for c, s in looks:
        cue = s["check"] == "placement_cue"
        want = creative_key.verdict(
            ads[s["ad_id"]], {"cue": cue, "requirement": s["cue"] if cue else s["requirement"], "window_ms": s.get("served_window_ms")}
        )
        if want is None:
            continue
        for m, v in [
            *s.get("votes", {}).items(),
            *([(s["read_by"] + " (from the description)", s["description_meets"])] if "read_by" in s else []),
            ("**final answer**", s["meets"]),
        ]:
            total[m] += 1
            right[m] += v == want
        if s["meets"] != want:
            wrong.append(f"{c} ({s['ad_id']})")
    settled = [c for c, s in looks if s["decided_by"] == "side-by-side comparison"]
    md += [
        "",
        "### Checking placement requirements",
        "",
        f"A model describes every image and served clip without knowing the requirement. Two models then view the media with the requirement, and another reads only the description. The two sides agreed in {share(sum(s['checks_agree'] for _, s in seen), len(seen))} of the checks. A stronger model compared the ads side by side in {len(set(settled))} cases"
        + (f" ({', '.join(sorted(set(settled)))})" if settled else "")
        + ".",
        "",
        "The last column uses `reference/creative_key.py`, an answer key a coding agent wrote by viewing the files. The agent never reads it, and no person has checked it.",
        "",
        "| Model | Checks | Same as the answer key |",
        "| --- | --- | --- |",
    ]
    md += [f"| {m} | {n} | {share(right[m], n)} |" for m, n in sorted(total.items(), key=lambda x: -x[1])]
    md += ["", "The final answer differs from the key in: " + (", ".join(wrong) or "none") + "."]
    ideas = [(c, s) for c, t in traces.items() for s in t if "idea_by" in s]
    if ideas:
        own = [c for c, s in ideas if s["idea_by"] == "stand-in"]
        saved = json.loads((HERE.parent / "agent" / "library" / "ideas.json").read_text(encoding="utf8"))
        back = [r["by"] for v in saved.values() for r in v.get("refused", [])]
        dropped = sum(v.get("dropped", 0) for v in saved.values())
        md += [
            "",
            "### Writing the creative ideas",
            "",
            f"{len(ideas)} cases need a new idea. A model wrote {share(len(ideas) - len(own), len(ideas))}. In the rest ({', '.join(own) or 'none'}) no try passed every check, so a line already in the ad stands in.",
            "",
            f"The model writes three options for each case. Across every run, the code checks dropped {dropped} options, and the second model sent whole sets back {len(back) - back.count('code')} times. These checks catch invented offers and ideas that miss the request. They cannot tell whether an idea will work. Only the proposed test can.",
        ]
    second = [(c, s) for c, t in traces.items() for s in t if s["step"] == "second_opinion" and s["verdict"] != "none"]
    if second:
        got = collections.Counter(s["verdict"] for _, s in second)
        md += [
            "",
            "## Second opinion",
            "",
            "A model picks and orders the ads for every case without seeing the plan. Code applies the same caps to its choice. Agreement supports a plan and does not prove it.",
            "",
            "| Result | Cases |",
            "| --- | --- |",
        ] + [f"| {k} | {share(got[k], len(second))} |" for k in ("same plan", "same ads, other amounts", "other ads")]
        md += [
            "",
            "Cases marked for a person: " + ", ".join(c for c, s in second if s["person_should_read"]) + ".",
            "",
            (HERE / "second_opinion_review.md").read_text(encoding="utf8").strip(),
        ]
    f = HERE / "judge_summary.json"
    if f.exists():
        j = json.loads(f.read_text(encoding="utf8"))
        real, bad = j["real"], j["planted"]
        md += [
            "",
            "## Model judge",
            "",
            f"`judge.py` asks a model to grade each explanation from 0 to 2 against the client's question and a fact sheet built from the plan columns. Graded by {', '.join(sorted({r['model'] for r in real}))}, which did not choose the wording.",
            "",
            "| Measure | Average | Full marks | Zero |",
            "| --- | --- | --- | --- |",
        ]
        for k, name in (("answers", "Answers the question"), ("supported", "Supported by the facts"), ("clear", "Clear to a client")):
            v = [r[k] for r in real]
            md.append(f"| {name} | {sum(v) / len(v):.2f} of 2 | {share(v.count(2), len(v))} | {v.count(0)} |")
        kinds = collections.defaultdict(lambda: [0, 0])
        for r in bad:
            kinds[r["planted"]][1] += 1
            kinds[r["planted"]][0] += min(r["answers"], r["supported"]) < 2
        md += [
            "",
            "**Can the judge be trusted?** Damaged explanations were hidden among the real ones. The judge was not told.",
            "",
            "| Planted damage | Marked down on answers or support |",
            "| --- | --- |",
        ]
        md += [f"| {k} | {a}/{b} |" for k, (a, b) in sorted(kinds.items())]
        low = sorted((r for r in real if min(r["answers"], r["supported"]) < 2), key=lambda r: r["answers"] + r["supported"])
        md += [
            "",
            f"{len(low)} real explanations lost a point on answers or support. The judge's grades are advice. They do not change the PASS or FAIL verdicts, which come from recomputed records."
            + (" The lowest:" if low else ""),
            "",
        ]
        if low:
            md += ["| Case | Answers | Supported | Judge's reason |", "| --- | --- | --- | --- |"]
            md += [
                f"| {r['case_id']} | {r['answers']} | {r['supported']} | {' '.join(r['problem'].split()).replace('|', '/')} |"
                for r in low[:25]
            ]
        note = HERE / "judge_review.md"
        if note.exists():
            md += ["", note.read_text(encoding="utf8").strip()]
    return md + [""]


def grades():
    f = HERE / "judge_summary.json"
    return {r["case_id"]: r for r in json.loads(f.read_text(encoding="utf8"))["real"]} if f.exists() else {}
