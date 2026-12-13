"""Retrieval tools. Every read is scoped to one case and cut off at `as_of`."""

import csv
import re
import sqlite3
from pathlib import Path

TABLES = ["ab_tests", "ad_limits", "ads", "case_scopes", "delivery_report", "outcome_reports", "secondary_reports", "video_segment_metrics"]


class Store:
    def __init__(self, dataset):
        self.root = Path(dataset)
        self.t = {}
        for name in TABLES:
            con = sqlite3.connect(f"file:{(self.root / (name + '.sqlite')).as_posix()}?mode=ro", uri=True)
            con.row_factory = sqlite3.Row
            self.t[name] = [dict(r) for r in con.execute(f'SELECT * FROM "{name}"')]
            con.close()
        self.ads = {a["ad_id"]: a for a in self.t["ads"]}
        self.scopes = {s["scope_id"]: s for s in self.t["case_scopes"]}
        self.deliveries = {d["delivery_id"]: d for d in self.t["delivery_report"]}
        self.by = {}
        for name, key in [
            ("case_scopes", "case_id"),
            ("delivery_report", "scope_id"),
            ("ad_limits", "scope_id"),
            ("outcome_reports", "delivery_id"),
            ("secondary_reports", "delivery_id"),
            ("video_segment_metrics", "delivery_id"),
            ("ab_tests", "delivery_id"),
        ]:
            idx = {}
            for r in self.t[name]:
                idx.setdefault(r[key], []).append(r)
            self.by[name] = idx
        self.briefs = {}
        for p in sorted((self.root / "campaign_briefs").glob("*.md")):
            text = p.read_text(encoding="utf8")
            m = re.search(r"`(campaign_\d+)`", text)
            self.briefs[m[1]] = {"path": f"campaign_briefs/{p.name}", "text": text}

    def requests(self, name="marketing_requests.csv"):
        with open(self.root / name, encoding="utf8", newline="") as f:
            return list(csv.DictReader(f))


class CaseTools:
    """The tool belt the agent uses for one request. Each call is written to the trace."""

    def __init__(self, store, request, trace):
        self.s, self.r, self.trace, self.as_of = store, request, trace, request["as_of"]

    def _log(self, tool, args, ids):
        self.trace.append({"step": "tool", "tool": tool, "args": args, "returned": ids})

    def brief(self):
        b = self.s.briefs[self.r["campaign_id"]]
        self._log("read_brief", {"campaign_id": self.r["campaign_id"]}, [b["path"]])
        return b

    def scopes(self):
        out = self.s.by["case_scopes"].get(self.r["case_id"], [])
        self._log(
            "get_scopes", {"case_id": self.r["case_id"]}, [f"{s['scope_id']}:{'eligible' if s['eligible'] else 'ineligible'}" for s in out]
        )
        return out

    def deliveries(self, scope_id):
        out = [d for d in self.s.by["delivery_report"].get(scope_id, []) if d["delivery_date"] <= self.as_of]
        self._log("get_deliveries", {"scope_id": scope_id}, [d["delivery_id"] for d in out])
        return out

    def limits(self, scope_id):
        """Returns (in force, not in force) limit rows; later-dated rows are only context."""
        rows = self.s.by["ad_limits"].get(scope_id, [])
        seen = [r for r in rows if r["reported_on"] <= self.as_of]
        current = {}
        for r in sorted(seen, key=lambda r: (r["effective_on"], r["reported_on"], int(r["limit_id"].split("_")[1]))):
            if r["effective_on"] <= self.as_of:
                current[r["ad_id"]] = r
        other = [r for r in seen if current.get(r["ad_id"]) is not r]
        self._log(
            "get_ad_limits",
            {"scope_id": scope_id, "cutoff": self.as_of},
            {"in_force": [r["limit_id"] for r in current.values()], "superseded_or_future": [r["limit_id"] for r in other]},
        )
        return current, other

    def outcomes(self, delivery_id):
        out = [r for r in self.s.by["outcome_reports"].get(delivery_id, []) if r["reported_on"] <= self.as_of]
        self._log("get_outcomes", {"delivery_id": delivery_id, "cutoff": self.as_of}, [r["report_id"] for r in out])
        return out

    def secondary(self, delivery_id):
        out = [r for r in self.s.by["secondary_reports"].get(delivery_id, []) if r["reported_on"] <= self.as_of]
        self._log("get_secondary", {"delivery_id": delivery_id, "cutoff": self.as_of}, [r["report_id"] for r in out])
        return out

    def segments(self, delivery_id):
        out = [r for r in self.s.by["video_segment_metrics"].get(delivery_id, []) if r["reported_on"] <= self.as_of]
        if out:
            self._log("get_video_segments", {"delivery_id": delivery_id}, [r["segment_report_id"] for r in out])
        return sorted(out, key=lambda r: r["segment_start_ms"])

    def comparisons(self, delivery_ids):
        out = {}
        for d in delivery_ids:
            for r in self.s.by["ab_tests"].get(d, []):
                if r["reported_on"] <= self.as_of:
                    out.setdefault(r["comparison_id"], []).append(r)
        if out:
            self._log("get_comparisons", {"deliveries": delivery_ids}, sorted(out))
        return out

    def ad(self, ad_id):
        a = self.s.ads[ad_id]
        self._log(
            "get_ad", {"ad_id": ad_id}, {"media": (a["media_path"] or "none").split("\n"), "button": a["cta"], "source": a["ad_source"]}
        )
        return a

    def reference_delivery(self, delivery_id):
        d = self.s.deliveries[delivery_id]
        self._log("get_reference_delivery", {"delivery_id": delivery_id}, [d["ad_id"], d["scope_id"]])
        return d, self.s.scopes[d["scope_id"]]
