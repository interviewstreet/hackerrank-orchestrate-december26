"""Claim-level provenance: which records each sentence of an answer rests on.

Every sentence of the rationale, the creative recommendations and the comparison findings is classified as
creative, statistical, numerical or factual. Figures are matched against the values of the case's own records.
A sentence is `traced` when each figure in it is found in a named record, `partly` or `untraced` when some or all
are not (usually a figure computed in the sentence), and `unattributed` when it has neither a figure nor a record
ID. The labels say where a statement can be checked, not that its wording is correct.
"""
from __future__ import annotations

import json
import re

from .data import Case, Store

_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_ID = re.compile(r"\b[a-z]+(?:[-_][a-z]+)*[-_]\d+\b")
_STAMP = re.compile(r"\b\d\d:\d\d(?:\.\d+)?\b")
_STATISTICAL = re.compile(r"\b(test|compar\w*|arm|randomi\w*|interval|caus\w*|overlap|lift|differ\w*)\b", re.I)


def _figures(text: str) -> list[str]:
    plain = _STAMP.sub(" ", _ID.sub(" ", text.replace(",", "")))
    return [f"{float(n):g}" for n in _NUMBER.findall(plain)]


def _index(store: Store, case: Case, evidence: list, comparisons: list) -> dict[str, set[str]]:
    """Figure to the IDs of the records that hold it."""
    found: dict[str, set[str]] = {}

    def add(source: str, *texts):
        for text in texts:
            for figure in _figures(str(text)):
                found.setdefault(figure, set()).add(source)

    request = case.request
    add("request", request["question"], request["budget_usd"], request["secondary_limit_pct"])
    add(f"brief:{request['campaign_id']}", store.brief(request["campaign_id"]))
    for item in evidence:
        add(item["source_id"], item["detail"])
    for pair in case.pairs:
        values = [f"{v:.2f}" for v in (pair.spend, pair.cost_per_outcome, pair.rate) if v is not None]
        add(f"{pair.ad_id}|{pair.scope_id}", *values, pair.outcomes, pair.numerator, pair.denominator,
            pair.scope["max_spend_usd"])
        for delivery_id in pair.delivery_ids:
            for part in store.segments.get(delivery_id, []):
                if part["reported_on"] <= request["as_of"]:
                    add(part["segment_report_id"], *[part[k] for k in part if k != "segment_report_id"],
                        part["segment_start_ms"] / 1000, part["segment_end_ms"] / 1000)
    for scope in case.scopes:
        for note in store.limits.get(scope["scope_id"], []):
            if note["reported_on"] <= request["as_of"]:
                add(note["limit_id"], note["reason"], note["max_spend_usd"])
    for row in comparisons:
        add(row.get("comparison_id") or "proposed test", json.dumps(row, ensure_ascii=False))
    return found


def trace_claims(store: Store, case: Case, rationale: str, recommendations: list, comparisons: list,
                 evidence: list) -> list[dict]:
    index = _index(store, case, evidence, comparisons)
    texts = [("rationale", rationale, None)]
    for rec in recommendations:
        for field in ("proposed_change", "reason"):
            texts.append(("creative", rec.get(field, ""), rec.get("source_id") or rec.get("ad_variant_id")))
    texts += [("comparison", c.get("finding", ""), c.get("comparison_id")) for c in comparisons]
    claims = []
    for origin, text, source in texts:
        for sentence in re.split(r"(?<=[.?!])\s+", text or ""):
            if len(sentence) < 8:
                continue
            figures = _figures(sentence)
            missing = [f for f in figures if f not in index]
            named = set(_ID.findall(sentence)) | ({source} if source else set())
            held = set().union(*(index[f] for f in figures if f in index))
            kind = ("creative" if origin == "creative" else
                    "statistical" if origin == "comparison" or _STATISTICAL.search(sentence) else
                    "numerical" if figures else "factual")
            status = (("untraced" if len(missing) == len(figures) else "partly") if missing else
                      "traced" if figures or named else "unattributed")
            claims.append({"claim": sentence, "kind": kind, "status": status,
                           "sources": sorted(named | held)[:8]})
    return claims
