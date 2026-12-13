"""Evaluator. Re-derives each case straight from the SQLite files and judges output.csv and the agent traces.

It does not import the agent. It shares only the dataset and the published output contract.

    python code/evaluation/main.py                # judge output.csv, write evaluation.md
    python code/evaluation/main.py --self-test    # corrupt good answers and confirm the checks catch them
"""

import argparse
import collections
import copy
import csv
import json
import math
import re
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import models  # noqa: E402

ROOT = HERE.parent.parent
HEADER = [
    "case_id",
    "allocations_json",
    "unallocated_budget_usd",
    "decision_metrics_json",
    "creative_recommendations_json",
    "comparisons_json",
    "evidence_refs_json",
    "rationale",
]
JSON_COLS = [c for c in HEADER if c.endswith("_json")]
STATUS = {"confirmed", "pending", "unavailable", "partial_window", "projected"}
NOT_SIGNED = ("Operational dashboard", "Planning deck", "Provisional")
TOL = 0.006


class Data:
    """Plain SQL access, one connection per file."""

    def __init__(self, root):
        self.root = Path(root)
        self.c = {}
        for f in self.root.glob("*.sqlite"):
            con = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True)
            con.row_factory = sqlite3.Row
            self.c[f.stem] = con
        self.dates = {}
        for t, k in (
            ("outcome_reports", "report_id"),
            ("secondary_reports", "report_id"),
            ("ab_tests", "comparison_id"),
            ("ad_limits", "limit_id"),
            ("video_segment_metrics", "segment_report_id"),
        ):
            for r in self.q(t, f"SELECT {k} AS i, MAX(reported_on) AS d FROM {t} GROUP BY {k}"):
                self.dates[r["i"]] = r["d"]
        for r in self.q("delivery_report", "SELECT delivery_id AS i, delivery_date AS d FROM delivery_report"):
            self.dates[r["i"]] = r["d"]
        self.scope = {r["scope_id"]: r for r in self.q("case_scopes", "SELECT * FROM case_scopes")}
        self.ad = {r["ad_id"]: r for r in self.q("ads", "SELECT * FROM ads")}
        self.requests = {}
        for n in ("marketing_requests.csv", "sample_marketing_requests.csv"):
            with open(self.root / n, encoding="utf8", newline="") as f:
                for r in csv.DictReader(f):
                    self.requests[r["case_id"]] = {**r, "_file": n}

    def q(self, db, sql, *a):
        return [dict(r) for r in self.c[db].execute(sql, a)]


def seq(x):
    return int(re.search(r"(\d+)$", x)[1])


def truth(db, req):
    """Independent evidence table: {(ad, scope): [delivery facts]} plus caps in force at as_of."""
    cut, out, caps = req["as_of"], {}, {}
    for s in db.q("case_scopes", "SELECT * FROM case_scopes WHERE case_id=?", req["case_id"]):
        for lim in db.q(
            "ad_limits", "SELECT * FROM ad_limits WHERE scope_id=? AND reported_on<=? AND effective_on<=?", s["scope_id"], cut, cut
        ):
            k = (lim["ad_id"], s["scope_id"])
            if k not in caps or (lim["effective_on"], lim["reported_on"], seq(lim["limit_id"])) > (
                caps[k]["effective_on"],
                caps[k]["reported_on"],
                seq(caps[k]["limit_id"]),
            ):
                caps[k] = lim
        for d in db.q("delivery_report", "SELECT * FROM delivery_report WHERE scope_id=? AND delivery_date<=?", s["scope_id"], cut):
            o = [
                r
                for r in db.q(
                    "outcome_reports",
                    "SELECT * FROM outcome_reports WHERE delivery_id=? AND event=? AND reported_on<=?",
                    d["delivery_id"],
                    req["success_event"],
                    cut,
                )
                if not (r["measurement_definition"] or "").startswith(NOT_SIGNED)
            ]
            m = db.q(
                "secondary_reports",
                "SELECT * FROM secondary_reports WHERE delivery_id=? AND metric=? AND reported_on<=?",
                d["delivery_id"],
                req["secondary_metric"],
                cut,
            )
            o = max(o, key=lambda r: (r["reported_on"], seq(r["report_id"]))) if o else None
            m = max(m, key=lambda r: (r["reported_on"], seq(r["report_id"]))) if m else None
            out.setdefault((d["ad_id"], s["scope_id"]), []).append({"d": d, "o": o, "s": m})
    return out, caps


def combine(rows):
    spend = sum(x["d"]["spend_usd"] for x in rows)
    n = None if any(x["o"] is None or x["o"]["count"] is None for x in rows) else sum(x["o"]["count"] for x in rows)
    bad = any(x["s"] is None or x["s"]["numerator"] is None or not x["s"]["denominator"] for x in rows)
    num, den = (None, None) if bad else (sum(x["s"]["numerator"] for x in rows), sum(x["s"]["denominator"] for x in rows))
    return spend, n, num, den


def ok_rate(req, rate):
    lim = float(req["secondary_limit_pct"])
    return rate <= lim + 1e-9 if req["secondary_operator"] == "<=" else rate >= lim - 1e-9


def value(req, spend, n, ad=None):
    if n is None:
        return None
    if req["objective"] == "net_value":
        v = unit_value(req, ad)
        return None if v is None else n * v - spend
    return n if req["objective"] == "max_confirmed_outcomes" else (spend / n if n else None)


def unit_value(req, ad):
    m = re.search(rf"\$([\d.]+)(?: per qualifying unit)? for {ad}\b", req["question"])
    if m:
        return float(m[1])
    return float(req["outcome_value_usd"]) - float(req["incentive_cost_usd"] or 0) if req["outcome_value_usd"] else None


def judge(db, row, trace):
    """Returns (findings per dimension, facts for the verdict line)."""
    f = {"Evidence": [], "Reasoning": [], "Decision": []}
    E, R, D = (f[k].append for k in ("Evidence", "Reasoning", "Decision"))
    req = db.requests[row["case_id"]]
    J = {c: json.loads(row[c]) for c in JSON_COLS}
    al, dm, refs = J["allocations_json"], J["decision_metrics_json"], J["evidence_refs_json"]
    tr, caps = truth(db, req)
    q, cut, budget = req["question"], req["as_of"], float(req["budget_usd"])

    # ---- Evidence
    ids = {x["source_id"] for x in refs}
    if not any(s.get("step") == "tool" and s.get("tool") == "read_brief" and s["args"]["campaign_id"] == req["campaign_id"] for s in trace):
        E("the trace does not show the client brief being read")
    named = set(re.findall(r"delivery_\d+", q))
    own_scopes = {s for _, s in tr} | {s for s, v in db.scope.items() if v["case_id"] == req["case_id"]}
    for x in refs:
        i = x["source_id"]
        if not (i in db.dates or i in db.scope or i in db.ad or i == req["case_id"]):
            E(f"unknown source {i}")
        elif i in db.dates and db.dates[i] > cut:
            E(f"{i} was published after {cut}")
        elif i in db.scope and db.scope[i]["case_id"] != req["case_id"]:
            E(f"{i} belongs to another case")
        elif (
            i.startswith("delivery_")
            and i not in named
            and db.q("delivery_report", "SELECT scope_id s FROM delivery_report WHERE delivery_id=?", i)[0]["s"] not in own_scopes
        ):
            E(f"{i} belongs to another case")
    retrieval(db, tr, dm, J["comparisons_json"], trace, cut, E)
    for a in al:
        for x in tr.get((a["ad_variant_id"], a["scope"]["scope_id"]), []):
            for need in (x["o"], x["s"]):
                if need and need["report_id"] not in ids:
                    E(f"funded result {need['report_id']} is not cited")
    if trace[-1].get("allocations") != al:
        E("the trace answer differs from output.csv")

    # ---- Reasoning: metrics
    table = {}
    for m in dm:
        k = (m["ad_variant_id"], m["scope"]["scope_id"])
        rows = tr.get(k)
        if not rows:
            R(f"{k[0]} in {k[1]} has no delivery by the cutoff")
            continue
        if not db.scope[k[1]]["eligible"]:
            R(f"{k[0]} metric comes from an ineligible scope")
        match = None
        for part in [rows] + [[x] for x in rows]:
            if abs(combine(part)[0] - m["spend_usd"]) < TOL:
                match = part
        if not match:
            R(f"{k[0]} spend {m['spend_usd']} does not match its deliveries")
            continue
        spend, n, num, den = combine(match)
        table.setdefault(k, []).append((spend, n, num, den, m))
        if m["qualifying_outcomes"] != n:
            R(f"{k[0]} outcomes {m['qualifying_outcomes']} should be {n}")
        p, s = m["primary"], m["secondary"]
        if {p["status"], s["status"]} - STATUS:
            R("unknown metric status")
        if p["status"] == "projected":
            price, proj = m["projected_spend_usd"], m["projected_outcomes"]
            if "booking options" not in q and proj != math.floor(price / spend * n + 1e-9):
                R(f"{k[0]} projection {proj} does not follow from {price}/{spend}x{n}")
        else:
            v = value(req, spend, n, k[0])
            if (v is None) != (p["value"] is None) or (v is not None and abs(v - p["value"]) > TOL):
                R(f"{k[0]} primary value {p['value']} should be {v}")
        rate = None if num is None else 100 * num / den
        if s["status"] == "partial_window":
            lo, hi = s["numerator"], s["numerator"] + s["unresolved"]
            if (s["meets_limit"] is True) != ok_rate(req, 100 * hi / s["denominator"]) or s["best_case_pct"] != 100 * lo / s["denominator"]:
                R("bounded rate is wrong")
        else:
            if (rate is None) != (s["value"] is None) or (rate is not None and abs(rate - s["value"]) > TOL):
                R(f"{k[0]} secondary value {s['value']} should be {rate}")
            if s["meets_limit"] != (None if rate is None else ok_rate(req, rate)):
                R(f"{k[0]} limit check is wrong")
        if s["operator"] != req["secondary_operator"] or float(s["limit"]) != float(req["secondary_limit_pct"]):
            R("secondary limit does not match the request")

    # ---- Reasoning: comparisons and creative claims
    for c in J["comparisons_json"]:
        if len(c["arms"]) != 2 or not c["varied"] or not c["held_fixed"]:
            R("comparison is missing arms, varied or held_fixed")
        if c["status"] == "analyzed":
            rows = db.q("ab_tests", "SELECT * FROM ab_tests WHERE comparison_id=? AND reported_on<=?", c["comparison_id"], cut)
            if sorted({r["arm_id"] for r in rows}) != sorted(c["arms"]):
                R(f"{c['comparison_id']} arms are wrong")
            for r in rows:
                for x in (y for v in tr.values() for y in v if y["d"]["delivery_id"] == r["delivery_id"]):
                    same = [
                        y
                        for v in tr.values()
                        for y in v
                        if y["d"]["delivery_id"] in {z["delivery_id"] for z in rows if z["arm_id"] == r["arm_id"]}
                    ]
                    n, one = combine(same)[1], x["o"] and x["o"]["count"]
                    if (
                        n is not None
                        and f" {n} " not in c["finding"]
                        and f" {one} " not in c["finding"]
                        and req["objective"] != "net_value"
                    ):
                        R(f"{c['comparison_id']} finding omits the {r['arm_id']} count")
            ads = [
                db.ad[
                    next(
                        v
                        for v in db.q(
                            "delivery_report",
                            "SELECT ad_id a FROM delivery_report WHERE delivery_id=?",
                            next(r["delivery_id"] for r in rows if r["arm_id"] == arm),
                        )
                    )["a"]
                ]
                for arm in sorted(c["arms"])
            ]
            text = " ".join(c["varied"])
            if (ads[0]["cta"] != ads[1]["cta"]) != ("button" in text):
                R("the button difference is misreported")
            if ads[0]["ad_copy"] != ads[1]["ad_copy"] and not re.search("copy|line", text):
                R("the copy difference is not reported")
            if len(c["varied"]) > 1 and re.search(r"credited to (that|the|it)", c["finding"]):
                R("one element is credited although several changed")
        else:
            if c["comparison_id"] is not None or not c.get("decision_rule"):
                R("proposed test lacks a decision rule or has an ID")
            elif f"{float(req['secondary_limit_pct']):g}%" not in c["decision_rule"] or "lowers cost per" not in c["decision_rule"]:
                R("the decision rule misses the primary metric or the secondary limit")
            if len(c["varied"]) != 1:
                R("the proposed test changes more than one thing")
            if set(c["varied"]) & set(c["held_fixed"]):
                R("the test both varies and holds one element")
            if "estimated_cost_usd" in c:
                left = budget - sum(a["allocation_usd"] for a in al)
                cost = c["estimated_cost_usd"]
                if "media_per_arm_usd" in c and abs(2 * c["media_per_arm_usd"] + c.get("setup_fee_usd", 0) - cost) > TOL:
                    R("test cost does not add up")
                if abs(c["available_for_test_usd"] - left) > TOL or c["fits_budget"] != (cost <= left + 1e-9):
                    R("test affordability is wrong")
                if "result_date" in c:
                    done = date.fromisoformat(c["start_date"]) + timedelta(days=c["delivery_days"] + c["review_days"])
                    if done.isoformat() != c["result_date"]:
                        R("test result date is wrong")
                    if c["sample_available"] != (c["available_per_arm"] >= c["sample_per_arm"]):
                        R("sample availability is wrong")
            elif re.search(r"media per arm", q):
                R("the request prices a test but no cost is given")
    for c in J["creative_recommendations_json"]:
        if c["source_id"] not in ids:
            R(f"creative source {c['source_id']} is not cited")
        said = re.match(r"ad_\d+", c.get("reference", ""))
        ad = db.ad.get(said[0] if said else c["ad_variant_id"] or "")
        m = re.search(r"first line: “(.*)”$", c.get("reference", ""))
        if ad and m and m[1] not in (ad["ad_copy"] or ""):
            R(f"quoted line is not in {ad['ad_id']}")
        for a, b in re.findall(r"00:([\d.]+)–00:([\d.]+)", c.get("reference", "")):
            if float(a) >= float(b):
                R("timestamp range is reversed")
    if (
        re.search(r"Suggest one idea|brief for one new|[Pp]ropose one follow-up|recommend a comparison", q)
        and not J["creative_recommendations_json"]
    ):
        R("the request asks for a creative idea and none is given")
    if re.search(r"[Pp]ropose one follow-up", q) and sorted(c["status"] for c in J["comparisons_json"]) != ["analyzed", "proposed"]:
        R("the request asks for the finished comparison and one follow-up")

    # ---- Decision
    total, per_scope = 0.0, collections.Counter()
    for a in al:
        ad, sid, amt = a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"])
        total += amt
        s = db.scope.get(sid)
        if s is None or s["case_id"] != req["case_id"] or not s["eligible"]:
            D(f"{sid} is not eligible for this request")
            continue
        per_scope[sid] += amt
        if db.ad[ad]["campaign_id"] != req["campaign_id"]:
            D(f"{ad} is not a client ad")
        lim = caps.get((ad, sid))
        if lim and (amt > (lim["max_spend_usd"] if lim["max_spend_usd"] is not None else 1e9) + TOL or lim["remaining_capacity"] == 0):
            D(f"{ad} is over its cap in force")
        ms = [m for m in dm if (m["ad_variant_id"], m["scope"]["scope_id"]) == (ad, sid)]
        if not any(m["secondary"]["meets_limit"] is True for m in ms):
            D(f"{ad} was funded without a settled pass on the secondary limit")
        if not any((m["qualifying_outcomes"] or 0) > 0 for m in ms):
            D(f"{ad} was funded without a settled outcome")
        n = re.search(r"at least (\d+) confirmed outcomes", q)
        if n and all((m["qualifying_outcomes"] or 0) < int(n[1]) for m in ms):
            D(f"{ad} is below the confirmed-outcome minimum")
        if amt <= 0:
            D("an allocation is not positive")
    for sid, amt in per_scope.items():
        if db.scope[sid]["max_spend_usd"] is not None and amt > db.scope[sid]["max_spend_usd"] + TOL:
            D(f"{sid} is over its placement cap")
    if total > budget + TOL or abs(budget - total - float(row["unallocated_budget_usd"])) > TOL:
        D("allocations and unallocated money do not add up to the budget")
    caps_txt = [(d, float(v)) for d, v in re.findall(r"shared cap published and effective on (\S+) (?:was|is) \$([\d.]+)", q) if d <= cut]
    shared = max(caps_txt)[1] if caps_txt else None
    if shared is not None and total > shared + TOL:
        D("the shared cap is exceeded")
    explanation(req, row["rationale"], al, tr, R)
    plan_change(db, req, row["rationale"], al, tr, R)
    if trace[-1].get("rationale") != row["rationale"]:
        E("the traced explanation differs from output.csv")
    note = optimum(db, req, tr, caps, table, al, per_scope, total, budget, shared, trace, D)
    return f, {
        "al": al,
        "dm": dm,
        "left": row["unallocated_budget_usd"],
        "refs": len(refs),
        "note": note,
        "cmp": J["comparisons_json"],
        "table": table,
        "kind": trace[-1].get("kind"),
    }


def retrieval(db, tr, dm, comps, trace, cut, E):
    """Nothing that could change the decision was left unread or left out of the answer."""
    read = {}
    for s in trace:
        if s.get("step") == "tool":
            read.setdefault((s["tool"], next(iter(s["args"].values())) if s["tool"] != "get_comparisons" else None), []).append(
                s["returned"]
            )
    shown = {(m["ad_variant_id"], m["scope"]["scope_id"]) for m in dm}
    used = {c["comparison_id"] for c in comps if c["status"] == "analyzed"}
    for (ad, sid), rows in tr.items():
        if not db.scope[sid]["eligible"]:
            continue
        if (ad, sid) not in shown:
            E(f"{ad} in {sid} was eligible and is missing from the metrics")
        if ("get_ad_limits", sid) not in read:
            E(f"the limits of {sid} were not read")
        if ("get_ad", ad) not in read:
            E(f"the creative record of {ad} was not read")
        for x in rows:
            d = x["d"]["delivery_id"]
            for tool, t in (("get_outcomes", "outcome_reports"), ("get_secondary", "secondary_reports")):
                want = {r["report_id"] for r in db.q(t, f"SELECT report_id FROM {t} WHERE delivery_id=? AND reported_on<=?", d, cut)}
                if not any(set(got) == want for got in read.get((tool, d), [])):
                    E(f"{tool} for {d} is missing or returned the wrong reports")
            for r in db.q("ab_tests", "SELECT DISTINCT comparison_id i FROM ab_tests WHERE delivery_id=? AND reported_on<=?", d, cut):
                if r["i"] not in used:
                    E(f"the finished test {r['i']} is not used")


def plan_change(db, req, text, al, tr, R):
    """Recompute every number in the sentence that says what would change the plan."""
    m = re.search(r"What would change this plan: (.*?)\.(?= Ad_\d+\b[^.]* has only| Idea to test|$)", text)
    up = req["secondary_operator"] == "<="
    for part in m[1].split("; ") if m else []:
        who = re.match(r"(?:the open \$[\d.]+ could go to )?(ad_\d+)(?: in (?:the )?(.+?))? (?:could|would|should|is|if)\b", part)
        rows = [
            (k, combine(v))
            for k, v in tr.items()
            if who and k[0] == who[1] and db.scope[k[1]]["eligible"] and (not who[2] or db.scope[k[1]]["region"] == who[2])
        ]
        rows += [(k, combine([x])) for k, v in tr.items() if who and k[0] == who[1] and len(v) > 1 for x in v]
        good = None
        n = re.search(r"(?:reached|dropped to|make it) (\d+) of (\d+)", part)
        if n:
            a, b = int(n[1]), int(n[2])
            good = any(f[3] == b for _, f in rows) and not ok_rate(req, 100 * a / b) and ok_rate(req, 100 * (a - 1 if up else a + 1) / b)
        n = re.search(r"(?:fell|rose) to (\d+) of (\d+) from (\d+)", part)
        if n:
            a, b = int(n[1]), int(n[2])
            good = (
                any(f[2] == int(n[3]) and f[3] == b for _, f in rows)
                and ok_rate(req, 100 * a / b)
                and not ok_rate(req, 100 * (a + 1 if up else a - 1) / b)
            )
        n = re.search(r"rose above \$([\d,.]*\d) per", part)
        if n:
            good = any(f[1] and abs(f[0] / f[1] - float(n[1].replace(",", ""))) < TOL for _, f in rows)
        n = re.search(r"fell below \$([\d,.]*\d) net per dollar", part)
        if n:
            good = any(f[1] is not None and abs(value(req, f[0], f[1], k[0]) / f[0] - float(n[1].replace(",", ""))) < TOL for k, f in rows)
        n = re.search(r"report due (\w{3}) (\d+)", part)
        if n:
            due = {x[k]["settles_on"] for key, _ in rows for x in tr[key] for k in ("o", "s") if x[k] and x[k]["settles_on"]}
            good = any(date.fromisoformat(d).strftime("%b") == n[1] and date.fromisoformat(d).day == int(n[2]) for d in due)
        elif "if its report" in part:
            good = any(f[1] is None or f[2] is None for _, f in rows)
        n = re.search(r"raised its \$([\d,.]*\d) cap", part)
        if n:
            good = any(a["ad_variant_id"] == who[1] and abs(a["allocation_usd"] - float(n[1].replace(",", ""))) < TOL for a in al)
        if not good:
            R(f"the plan-change line is not supported: {part}")
    for ad, n in re.findall(r"[Aa]d_(\d+)\b[^.]*? has only (\d+) settled result", text):
        if not any(f[1] == int(n) for k, v in tr.items() if k[0] == "ad_" + ad for f in [combine(v)] + [combine([x]) for x in v]):
            R(f"ad_{ad} does not have {n} settled results")


def explanation(req, text, al, tr, R):
    """Check the rationale against the database: funded ads and amounts are named, and stated results are that ad's results."""
    low = text.lower()
    for a in al:
        if a["ad_variant_id"] not in low or f"${a['allocation_usd']:,g}" not in text:
            R(f"the explanation does not name {a['ad_variant_id']} with ${a['allocation_usd']:g}")
    if not al and not re.search(r"\b(nothing|neither|no|not|keep)\b", low):
        R("the explanation does not say that nothing is funded")
    facts = {}
    for (ad, _), rows in tr.items():
        facts.setdefault(ad, []).extend(combine(p) for p in [rows] + [[x] for x in rows])
    for ad in (
        {"ad_" + x for x in re.findall(r"[Aa]d_(\d+)", text)} - set(facts) - {"ad_" + x for x in re.findall(r"ad_(\d+)", req["question"])}
    ):
        R(f"the explanation names {ad}, which is not in this case")
    last = None
    for m in re.finditer(r"[Aa]d_(\d+)|\bproduced ([\d,]+) [^$.]*? at \$([\d,.]+\d) each|([\d,]+) of ([\d,]+) \(([\d.]+)%\)", text):
        if m[1]:
            last = "ad_" + m[1]
        elif m[2]:
            n, cost = int(m[2].replace(",", "")), float(m[3].replace(",", ""))
            if not any(f[1] == n and n and abs(f[0] / n - cost) < TOL for f in facts.get(last, [])):
                R(f"the explanation gives {last} {n} outcomes at ${cost:g}, which the reports do not show")
        else:
            a, b = int(m[4].replace(",", "")), int(m[5].replace(",", ""))
            if abs(100 * a / b - float(m[6])) > TOL:
                R(f"{a} of {b} is not {m[6]}%")
    for x in re.findall(r"(?:under|over|at|misses|passes|above|below) the ([\d.]+)%", text):
        if abs(float(x) - float(req["secondary_limit_pct"])) > TOL:
            R(f"the explanation states a {x}% limit")


def excluded(trace):
    """Ads the agent ruled out for a reason outside the numbers, with the traced reason."""
    out = {}
    for s in trace:
        if s.get("step") != "decide":
            continue
        if s["check"] in ("placement_requirement", "placement_cue") and not s["meets"]:
            out[s["ad_id"]] = "does not show what the placement requires"
        if s["check"] == "zero_live_mode_misroutes" and s["misroutes"] != 0:
            out[s["ad_id"]] = "live-mode review is not clean"
        if s["check"] == "image_address" and not s["crop_removes_address"]:
            out["*"] = "image prints another store's address"
    return out


def optimum(db, req, tr, caps, table, al, per_scope, total, budget, shared, trace, D):
    """No passing, better-value ad may have been skipped while it still had room."""
    q = req["question"]
    out = excluded(trace)
    if "fixed booking options" in q:
        return options(req, al, D)
    blocks = "Book at most one complete block" in q or "full-budget alternatives" in q
    n_min = re.search(r"at least (\d+) confirmed outcomes", q)
    dirty = {(s["ad_id"]) for s in trace if s.get("step") == "pooling" and not s["pooled"]}
    cand = []
    for (ad, sid), rows in table.items():
        for spend, n, num, den, m in rows:
            if not (n and m["secondary"]["meets_limit"] is True) or not db.scope[sid]["eligible"] or ad in out or "*" in out or ad in dirty:
                continue
            if n_min and n < int(n_min[1]):
                continue
            v = unit_value(req, ad)
            score = (n * v - spend) / spend if req["objective"] == "net_value" and v else n / spend
            lim = caps.get((ad, sid))
            cap = min([x for x in ((lim or {}).get("max_spend_usd"), db.scope[sid]["max_spend_usd"], budget) if x is not None])
            if lim and lim["remaining_capacity"] == 0:
                cap = 0
            cand.append([score, ad, sid, cap, spend, n, lim])
    got = {(a["ad_variant_id"], a["scope"]["scope_id"]): a["allocation_usd"] for a in al}
    if blocks:
        best, pick = 0, None
        inc = float(req["incentive_cost_usd"] or 0)
        for _, ad, sid, cap, spend, n, lim in cand:
            price = lim["max_spend_usd"]
            proj = math.floor(price / spend * n + 1e-9)
            c = re.search(r"Contribution is \$([\d.]+) per", lim["reason"])
            sc = proj * (float(c[1]) - inc) - price if c else proj
            if price <= budget and sc > best:
                best, pick = sc, {(ad, sid): price}
        if got != (pick or {}):
            D(f"the best complete booking is {pick}")
        return "recomputed the best complete booking"
    # spend in order of value, each inside its own, placement and shared caps
    left, room, pool, want = budget, collections.Counter(), shared, {}
    tie = {}
    for c in sorted(cand, key=lambda c: -c[0]):
        ad, sid = c[1], c[2]
        amt = min(
            left,
            c[3] - 0,
            (db.scope[sid]["max_spend_usd"] if db.scope[sid]["max_spend_usd"] is not None else budget) - room[sid],
            pool if pool is not None else 1e9,
        )
        tie.setdefault(round(c[0], 9), []).append((ad, sid))
        if amt > 0 and (ad, sid) not in want:
            want[(ad, sid)] = amt
            left -= amt
            room[sid] += amt
            pool = None if pool is None else pool - amt
    if {k: round(v, 2) for k, v in want.items()} != {k: round(v, 2) for k, v in got.items()}:
        tied = any(len(v) > 1 and set(want) ^ set(got) <= set(v) for v in tie.values())
        if not (tied and abs(sum(want.values()) - total) < TOL):
            D(f"value order gives {want}")
    return (
        "; ".join(f"{k} skipped, it {v}" if k != "*" else f"nothing can run, the {v}" for k, v in out.items())
        or "value order inside every cap reproduces the split"
    )


def options(req, al, D):
    """Re-enumerate the fixed bookings from the numbers in the request and keep the best one inside every limit."""
    q, lim, budget = req["question"], float(req["secondary_limit_pct"]), float(req["budget_usd"])
    solo = {
        m[2]: (int(m[0]), int(m[3]), int(m[5]), int(m[4]))
        for m in re.findall(
            r"spend \$(\d+) on (ad_\d+) in (Seattle|Boston) for (\d+) qualifying orders from (\d+) installs with (\d+) expected", q
        )
    }
    b = re.search(
        r"spend \$(\d+) on Seattle ad_\d+ for (\d+) qualifying orders and \$(\d+) on Boston ad_\d+ for (\d+)\. The bundle projects (\d+) uninstall from (\d+) Seattle installs and (\d+) from (\d+)",
        q,
    )
    b = [int(x) for x in b.groups()]
    # (cost, orders, uninstalls, installs) per market
    plans = {
        "both": [solo["Seattle"], solo["Boston"]],
        "seattle": [solo["Seattle"]],
        "boston": [solo["Boston"]],
        "bundle": [(b[0], b[1], b[4], b[5]), (b[2], b[3], b[6], b[7])],
    }
    per = re.search(r"(\d+)% uninstall cap in every funded market", q)
    good = {
        k: sum(c[1] for c in v)
        for k, v in plans.items()
        if sum(c[0] for c in v) <= budget
        and 100 * sum(c[2] for c in v) / sum(c[3] for c in v) <= lim + 1e-9
        and (not per or all(100 * c[2] / c[3] <= float(per[1]) + 1e-9 for c in v))
    }
    best = max(good, key=good.get)
    if sorted(a["allocation_usd"] for a in al) != sorted(c[0] for c in plans[best]):
        D(f"the {best} option is best")
    return f"re-enumerated the fixed booking options, best is {best}"


def contract(rows, want):
    errs = []
    if list(rows[0]) != HEADER:
        errs.append("header differs from the contract")
    got = [r["case_id"] for r in rows]
    if sorted(got) != sorted(want) or len(set(got)) != len(got):
        errs.append("case IDs do not match the requests")
    for r in rows:
        for c in JSON_COLS:
            try:
                v = json.loads(r[c])
                assert isinstance(v, list) and all(isinstance(x, dict) for x in v)
            except (ValueError, AssertionError):
                errs.append(f"{r['case_id']} {c} is not an array of objects")
    return errs


def load(out, traces):
    with open(out, encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    return rows, {r["case_id"]: [json.loads(x) for x in open(Path(traces) / f"{r['case_id']}.jsonl", encoding="utf8")] for r in rows}


def line(row, f, x, req):
    funded = "; ".join(f"{a['ad_variant_id']} ${a['allocation_usd']}" for a in x["al"]) or "none"
    ev = "; ".join(f["Evidence"]) or f"brief read, {x['refs']} sources cited, none after {req['as_of']}"
    n = len(x["dm"])
    tests = collections.Counter(c["status"] for c in x["cmp"])
    rs = "; ".join(f["Reasoning"]) or f"{n} ad result{'s' if n != 1 else ''} recomputed" + "".join(
        f", {v} {k} test{'s' if v > 1 else ''} checked" for k, v in tests.items()
    )
    rates = []
    for a in x["al"]:
        m = next(m for m in x["dm"] if m["ad_variant_id"] == a["ad_variant_id"] and m["scope"] == a["scope"])["secondary"]
        rates.append(
            f"{a['ad_variant_id']} {m['value']}%" if m["value"] is not None else f"{a['ad_variant_id']} {m['worst_case_pct']}% at worst"
        )
    de = "; ".join(f["Decision"]) or (
        f"funded {funded}, ${x['left']} open"
        + (f"; {', '.join(rates)} {req['secondary_operator']} {float(req['secondary_limit_pct']):g}%" if rates else "; no option qualifies")
        + f"; {x['note']}"
    )
    v = "PASS" if not any(f.values()) else "FAIL"
    return f"| {row['case_id']} | {v} | {x['kind']} | {ev} | {rs} | {de} |".replace("\n", " ")


def mutations(db, rows, traces):
    """Plausible mistakes. Each must turn a passing case into a failing one."""

    def edit(r, col, fn):
        r = dict(r)
        v = json.loads(r[col])
        fn(v)
        r[col] = json.dumps(v, ensure_ascii=False)
        if "@late" in r[col]:
            cut = db.requests[r["case_id"]]["as_of"]
            i = next((i for i, d in db.dates.items() if i.startswith("outcome-report") and d > cut), None)
            r[col] = r[col].replace("@late", i or "outcome-report_999999")
        return r

    def over(v):
        v[0]["allocation_usd"] += 25

    def swap(v):
        v[0]["scope"]["scope_id"] = "scope_110"

    def rate(v):
        v[0]["secondary"]["value"] = 1.23

    def count(v):
        v[0]["qualifying_outcomes"] = (v[0]["qualifying_outcomes"] or 0) + 3

    def src(v):
        v.append({"source_id": "outcome-report_999999", "detail": "x"})

    def late(v):
        v.append({"source_id": "@late", "detail": "x"})

    def drop(v):
        v[:] = [x for x in v if not x["source_id"].startswith("secondary-report")]

    def arms(v):
        v[0]["varied"] = v[0]["varied"] + ["button"]

    def fits(v):
        for c in v:
            if "fits_budget" in c:
                c["fits_budget"] = not c["fits_budget"]

    def leave_out(v):
        del v[-1]

    def ignore(v):
        v[:] = [c for c in v if c["status"] != "analyzed"]

    tests = [
        ("allocation above budget", "allocations_json", over, lambda r: r["allocations_json"] != "[]"),
        ("allocation to another case's scope", "allocations_json", swap, lambda r: r["allocations_json"] != "[]"),
        ("wrong secondary rate", "decision_metrics_json", rate, lambda r: '"confirmed","limit"' in r["decision_metrics_json"]),
        ("inflated outcome count", "decision_metrics_json", count, lambda r: True),
        ("evidence from after the cutoff", "evidence_refs_json", late, lambda r: True),
        ("made-up source", "evidence_refs_json", src, lambda r: True),
        ("funded limit check not cited", "evidence_refs_json", drop, lambda r: r["allocations_json"] != "[]"),
        (
            "false button difference",
            "comparisons_json",
            arms,
            lambda r: '"analyzed"' in r["comparisons_json"] and "button (" not in r["comparisons_json"],
        ),
        (
            "passing rival left out of the answer",
            "decision_metrics_json",
            leave_out,
            lambda r: len(json.loads(r["decision_metrics_json"])) > 1,
        ),
        ("finished test ignored", "comparisons_json", ignore, lambda r: '"analyzed"' in r["comparisons_json"]),
        ("wrong test affordability", "comparisons_json", fits, lambda r: "fits_budget" in r["comparisons_json"]),
    ]
    for name, col, fn, when in tests:
        yield name, [(edit(r, col, fn), copy.deepcopy(traces[r["case_id"]])) for r in rows if when(r)][:40]

    def reword(fn):
        out = []
        for r in rows:
            new = fn(r["rationale"])
            if new != r["rationale"] and len(out) < 40:
                t = copy.deepcopy(traces[r["case_id"]])
                t[-1]["rationale"] = new  # keep trace and CSV equal, so only the content check can catch it
                out.append(({**r, "rationale": new}, t))
        return out

    yield "explanation with a wrong outcome count", reword(
        lambda x: re.sub(r"produced (\d+) ", lambda m: f"produced {int(m[1]) + 7} ", x, count=1)
    )
    yield "explanation with a wrong limit", reword(
        lambda x: re.sub(r"under the (\d+)% limit", lambda m: f"under the {int(m[1]) + 5}% limit", x, count=1)
    )
    yield "wrong tipping point", reword(lambda x: re.sub(r"(reached|make it) (\d+) of", lambda m: f"{m[1]} {int(m[2]) + 2} of", x, count=1))
    yield "wrong price for the next-best ad", reword(
        lambda x: re.sub(r"rose above \$(\d+)", lambda m: f"rose above ${int(m[1]) + 2}", x, count=1)
    )

    def cut_tool(tool):
        return [(r, [s for s in traces[r["case_id"]] if not (s.get("step") == "tool" and s["tool"] == tool)]) for r in rows[:40]]

    yield "limit reports never read", cut_tool("get_secondary")
    yield "explanation that names another ad", reword(lambda x: re.sub(r"[Aa]d_\d+", "ad_999", x, count=1))


def main():
    sys.stdout.reconfigure(encoding="utf8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=str(ROOT / "dataset"))
    ap.add_argument("--out", default=str(ROOT / "output.csv"))
    ap.add_argument("--traces", default=str(HERE.parent / "traces"))
    ap.add_argument("--report", default=str(HERE / "evaluation.md"))
    ap.add_argument("--requests", default="marketing_requests.csv")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    db = Data(a.dataset)
    rows, traces = load(a.out, a.traces)
    want = [k for k, r in db.requests.items() if r["_file"] == a.requests]
    errs = contract(rows, want)
    caught = []
    for name, cases in mutations(db, rows, traces):
        n = sum(any(judge(db, r, t)[0].values()) for r, t in cases)
        caught.append((name, n, len(cases)))
    if a.self_test:
        for name, n, m in caught:
            print(f"{'ok ' if n == m else 'MISS'} {name}: {n}/{m}")
        return
    lines, fails, dims = [], [], collections.Counter()
    for r in rows:
        f, x = judge(db, r, traces[r["case_id"]])
        for k, v in f.items():
            dims[k] += bool(v)
        if any(f.values()):
            fails.append((r["case_id"], {k: v for k, v in f.items() if v}))
        lines.append(line(r, f, x, db.requests[r["case_id"]]))
    md = [
        "# Evaluation",
        "",
        f"{len(rows) - len(fails)} of {len(rows)} scored cases pass. " + (f"{len(fails)} fail." if fails else "None fail."),
        "",
        "The evaluator reads the SQLite files with its own queries and does not import the agent. It recomputes every metric and the budget split, then compares them with `output.csv` and the case trace in `code/traces/`. These checks use no model. A model judge then grades the explanations.",
        "",
        "| Dimension | Cases passing | What is checked |",
        "| --- | --- | --- |",
        f"| Evidence | {len(rows) - dims['Evidence']}/{len(rows)} | The brief was read. Every report, limit and creative record the case needs was read, no eligible ad or finished test was left out, and nothing came from after `as_of`. Every cited source exists and belongs to the case. Funded results are cited. |",
        f"| Reasoning | {len(rows) - dims['Reasoning']}/{len(rows)} | Spend, outcomes, primary and secondary values match the records. Completed tests report the real differences. Proposed tests change one thing and have a decision rule. Test cost and dates add up. The explanation names each funded ad and amount, and its stated counts, costs and limit match the reports. Every number in the plan-change line is recomputed. |",
        f"| Decision | {len(rows) - dims['Decision']}/{len(rows)} | Only eligible client placements are funded, inside budget and every cap, with a settled pass on the secondary limit. The split matches an independent value ranking. |",
        "",
        "Output contract: "
        + ("; ".join(errs) if errs else "header, 500 unique case IDs and all JSON cells are valid." if len(rows) == 500 else "valid."),
        "",
        "## Do the checks catch mistakes?",
        "",
        "Each row damages answers that pass and counts how many the evaluator then rejects.",
        "",
        "| Planted mistake | Caught |",
        "| --- | --- |",
    ]
    md += [f"| {name} | {n}/{m} |" for name, n, m in caught]
    md += (
        [""]
        + models.section(traces, list(db.ad.values()))
        + [
            "## What this does not prove",
            "",
            "- Models describe the media and decide whether a creative meets a placement requirement. The table above compares them with an answer key written by the coding agent. No person has checked the key, and scene times from a model can be off by a few tenths of a second.",
            "- When an ad is skipped because it does not show what a placement requires, the evaluator accepts the traced creative check. Those cases name the skipped ad in the Decision column.",
            "- Gemini chooses which sentences of the rules draft stay in the explanation. The record checks cover their facts. Whether a dropped sentence would have helped the client is left to the model judge.",
            "- The usefulness of creative ideas is not scored here.",
            "",
            "## Verdicts",
            "",
            "| Case | Verdict | Request type | Evidence | Reasoning | Decision |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        + lines
    )
    Path(a.report).write_text("\n".join(md) + "\n", encoding="utf8", newline="\n")
    print(f"{len(rows) - len(fails)}/{len(rows)} pass; contract: {errs or 'ok'}")
    for c, v in fails[:40]:
        print(c, v)


if __name__ == "__main__":
    main()
