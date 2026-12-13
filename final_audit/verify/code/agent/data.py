"""Retrieval tools. Every query is cut off at the request's as_of date."""
import re
import sqlite3
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "dataset"
FUTURE = re.compile(r"next-cycle|next allocation window|not approved for the current", re.I)


@lru_cache(maxsize=None)
def table(name):
    con = sqlite3.connect(f"file:{DATA / (name + '.sqlite')}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(f"select * from {name}")]
    con.close()
    return rows


@lru_cache(maxsize=None)
def index(name, key):
    out = {}
    for row in table(name):
        out.setdefault(row[key], []).append(row)
    return out


@lru_cache(None)
def brief(campaign_id):
    for p in (DATA / "campaign_briefs").glob("*.md"):
        text = p.read_text(encoding="utf-8")
        if f"`{campaign_id}`" in text:
            return text
    return ""


def ad(ad_id):
    return index("ads", "ad_id").get(ad_id, [{}])[0]


def scopes(case_id):
    return index("case_scopes", "case_id").get(case_id, [])


def visible(rows, as_of, field="reported_on"):
    return [r for r in rows if r.get(field) and r[field] <= as_of]


def ad_limit(scope_id, ad_id, as_of):
    """Latest ad-specific limit that is published, in effect and for this booking."""
    rows = [r for r in index("ad_limits", "scope_id").get(scope_id, [])
            if r["ad_id"] == ad_id and r["reported_on"] <= as_of
            and (r["effective_on"] or r["reported_on"]) <= as_of
            and not FUTURE.search(r["reason"] or "")]
    return max(rows, key=lambda r: (r["effective_on"] or "", r["reported_on"])) if rows else None


def latest(rows, as_of):
    rows = visible(rows, as_of)
    return max(rows, key=lambda r: r["reported_on"]) if rows else None


def delivery_evidence(delivery, event, metric, as_of):
    did = delivery["delivery_id"]
    out = latest([r for r in index("outcome_reports", "delivery_id").get(did, [])
                  if r["event"] == event and r["stage"]=="outcome" and not re.search("operational dashboard|dashboard placeholder",r["measurement_definition"] or "",re.I)], as_of)
    if out and (out["count"] is None or (out["settles_on"] or "") > as_of):
        out = None
    sec = latest([r for r in index("secondary_reports", "delivery_id").get(did, [])
                  if r["metric"] == metric], as_of)
    if sec and (sec["numerator"] is None or (sec["settles_on"] or "") > as_of):
        sec = None
    return out, sec


def evidence(case):
    """One record per (scope, ad) with pooled deliveries visible at the cutoff."""
    as_of, records = case["as_of"], []
    for scope in scopes(case["case_id"]):
        by_ad = {}
        for d in index("delivery_report", "scope_id").get(scope["scope_id"], []):
            if d["delivery_date"] <= as_of:
                by_ad.setdefault(d["ad_id"], []).append(d)
        for ad_id, deliveries in by_ad.items():
            rec = dict(scope=scope, ad_id=ad_id, spend=0.0, outcomes=0, num=0, den=0,
                       sources=[], deliveries=[d["delivery_id"] for d in deliveries],
                       outcome_pending=False, secondary_pending=False)
            for d in deliveries:
                out, sec = delivery_evidence(d, case["success_event"], case["secondary_metric"], as_of)
                if out:
                    rec["outcomes"] += out["count"]
                    rec["spend"] += d["spend_usd"]
                    rec["sources"].append((out["report_id"], f"{ad_id}: {out['count']} qualifying outcomes"))
                    rec["sources"].append((d["delivery_id"], f"{ad_id}: ${d['spend_usd']:g} historical spend"))
                else:
                    rec["outcome_pending"] = True
                    pending=latest([v for v in index("outcome_reports","delivery_id").get(d["delivery_id"],[]) if v["event"]==case["success_event"] and v["stage"]=="outcome" and v["count"] is None],as_of)
                    if pending:rec["sources"].append((pending["report_id"],f"{ad_id} awaiting qualification"))
                if sec:
                    rec["num"] += sec["numerator"]
                    rec["den"] += sec["denominator"]
                    rec["sources"].append((sec["report_id"], f"{ad_id}: {sec['numerator']}/{sec['denominator']} {sec['metric']}"))
                else:
                    rec["secondary_pending"] = True
                    pending=latest([v for v in index('secondary_reports','delivery_id').get(d['delivery_id'],[]) if v['metric']==case['secondary_metric']],as_of)
                    if pending:
                        rec['sources'].append((pending['report_id'],f"{ad_id} review pending until {pending['settles_on']}"))
            records.append(rec)
    return records


def contribution(scope_id, ad_id, as_of):
    """Signed per-order contribution recorded on the limit that applies now."""
    row = ad_limit(scope_id, ad_id, as_of)
    found = row and re.search(r"Contribution is \$(\d+(?:\.\d+)?)", row["reason"] or "")
    return float(found.group(1)) if found else None

