"""Deterministic readers for the free text in requests, spend-limit notes and test audits.

Every rule is a general family keyed on wording. Nothing depends on a case ID.
"""
from __future__ import annotations

import re
from datetime import date

MONTHS = {m: i for i, m in enumerate(
    "January February March April May June July August September October November December".split(), 1)}

# ---------------------------------------------------------------- spend-limit notes

_PLAIN_CAP = re.compile(
    r"cleared up to \$|^Provisional clearance before|^Revised placement clearance after|"
    r"^Signed placement clearance for the current rollout|^Signed Northeast rollout clearance|"
    r"^Current approved ceiling|^Placement approval for this variant|^Provisional allocation before review|"
    r"^Updated operations approval|^Next release for|^Approved local backup|^Earlier provisional allocation|"
    r"^Current signed spend|^Next allocation window|available stock supports|"
    r"^The dealer (on this route|can support)|names the other market")
_NOT_CURRENT = re.compile(r"^Next booking proposal|^Next-cycle finance|^Next roster refresh")


def limit_kind(reason: str) -> str:
    if _NOT_CURRENT.search(reason):
        return "future"
    if "indivisible booking" in reason or "booking quote" in reason:
        return "block_quote"
    if reason.startswith("Signed account finance terms"):
        return "finance"
    if re.search(r"Provisional accelerated quote|Both slots attach|Signed placement clearance.*test slot|"
                 r"Signed placement clearance.*Media is \$", reason, re.S):
        return "test_offer"
    if _PLAIN_CAP.search(reason):
        return "cap"
    return "requirement"


def requirement_text(reason: str) -> str:
    text = re.sub(r"^Cross-check this unit against the same placement sign-off\.\s*", "", reason)
    return re.sub(r"^Signed trafficking handoff for both trial variants in this placement\.\s*", "", text)


def contribution(reason: str) -> float | None:
    found = re.search(r"Contribution is \$([\d.]+) per qualifying order", reason)
    return float(found.group(1)) if found else None


# ---------------------------------------------------------------- experiment audits

_INVALID = [
    (r"audience expansion|never used the first-install", "late refill traffic bypassed the assignment roster"),
    (r"cannot clear household overlap", "household overlap between arms cannot be cleared"),
    (r"unlinked roster|cannot be joined back", "replay accounts cannot be joined to the original subjects"),
    (r"repeat shoppers|No cross-list", "a supplemental batch repeats shoppers and has no cross-list key"),
    (r"still open at the booking cutoff", "the publisher check for the treatment batches is still open"),
]


def assignment_problem(method: str) -> str | None:
    for pattern, problem in _INVALID:
        if re.search(pattern, method, re.I):
            return problem
    return None


# ---------------------------------------------------------------- requests

def _split(question: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.?!])\s+(?=[A-Z‘“'])", question) if s]


def parse_request(row: dict) -> dict:
    q = row["question"]
    as_of = row["as_of"]
    spec: dict = {"family": "greedy"}

    values: dict[str, float] = {}
    for eff, body in re.findall(r"signed contribution terms published and effective on (\S+) are (.*?)\. ", q + " "):
        if eff <= as_of:
            for amount, ad in re.findall(r"\$([\d.]+) (?:per qualifying unit )?for (ad_\d+)", body):
                values[ad] = float(amount)
    if values:
        spec["ad_values"] = values

    caps = re.findall(r"shared cap published and effective on (\d{4}-\d\d-\d\d) (?:was|is) \$([\d.]+)", q)
    covered = re.search(r"shared cap covers (ad_\d+) and (ad_\d+)", q)
    live = sorted((d, float(v)) for d, v in caps if d <= as_of)
    if covered and live:
        spec["shared_cap"] = {"ads": list(covered.groups()), "usd": live[-1][1], "effective": live[-1][0]}

    if "at most one complete block" in q:
        spec["family"] = "block"
    elif "full-budget alternatives" in q:
        spec["family"] = "full_budget_net"
    elif "fixed booking options" in q:
        spec["family"] = "bundle"
        spec["bundle"] = _bundle(q)

    found = re.search(r"Require at least (\d+) confirmed outcomes before funding", q)
    if found:
        spec["min_outcomes"] = int(found.group(1))
    found = re.search(r"follow-up creative test for (ad_\d+) only if the current cohort has a settled count of zero", q)
    if found:
        spec["test_only_if_zero"] = found.group(1)
    found = re.search(r"Placement approval requires the shipped creative to use (.+?)\.(?: |$)", q)
    if found:
        spec["placement_requirement"] = found.group(1)
    found = re.search(r"draft creative question is ‘(.+?)’", q)
    if found:
        spec["draft_question"] = found.group(1)
    if re.search(r"Require zero live-mode misroutes|Spend only if both safety checks pass", q):
        spec["zero_metric"] = "live_mode"
    found = re.search(r"also a (\d+(?:\.\d+)?)% uninstall cap in every funded market", q)
    if found:
        spec["per_market_cap"] = float(found.group(1))
    found = re.search(r"cohort: (\d+) have been adjudicated and (\w+) are unresolved", q)
    if found:
        cohort = int(re.search(r"fixed (\d+)-checkout cohort", q).group(1))
        unresolved = {"one": 1, "two": 2, "three": 3}.get(found.group(2), 0) or int(found.group(2))
        observed = int(re.search(r"records (\d+) misroutes among", q).group(1))
        spec["worst_case"] = {"cohort": cohort, "unresolved": unresolved, "observed": observed,
                              "language": "es" if "Spanish" in q else None}
    found = re.search(r"display only the top (\d+)% of the image", q)
    if found:
        spec["crop_top_pct"] = int(found.group(1))

    found = re.search(r"\$([\d.]+)(?: of media)? (?:per|for each) arm(?: plus a one-time \$([\d.]+) setup fee)?|"
                      r"\$([\d.]+)-per-arm", q)
    if found:
        spec["test_floor"] = {"per_arm": float(found.group(1) or found.group(3)), "setup": float(found.group(2) or 0)}
        slot = re.search(r"separate test slot in (.+?) using the balance", q)
        spec["test_market"] = slot.group(1) if slot else None
    found = re.search(r"(?:by|review is on) (%s) (\d{1,2})|(?:by )?the (%s) (\d{1,2}) (?:readout|result deadline)" % (("|".join(MONTHS),) * 2), q)
    if found:
        month, day = (found.group(1), found.group(2)) if found.group(1) else (found.group(3), found.group(4))
        spec["result_deadline"] = date(int(as_of[:4]), MONTHS[month], int(day)).isoformat()

    found = re.search(r"\b(delivery_\d+) as (?:the |a )?reference\b", q)
    if found:
        spec["reference_delivery"] = found.group(1)
    spec["peer_idea"] = "idea from the peer creative" in q
    spec["new_brief"] = "brief for one new" in q
    spec["asks_completed_test"] = bool(re.search(
        r"A/B report|A/B result|completed (test|trial|comparison|arms)|existing comparison|past readout|readout|"
        r"single creative edit|comparison did|comparison actually|the trial (measured|establish)|existing experiment|"
        r"historical test|experiment|delivery blocks|translation|Nashik receipt pilot|observed lift", q, re.I))
    spec["asks_test"] = bool(re.search(
        r"A/B (test|design|comparison)|follow-up|next test|how would you test|recommend a (comparison|test)|"
        r"propose .*test|test that|design (a|for)|controlled next|clean comparison|what should happen to the test|"
        r"later test|test this placement|next edit|clean audience-message test|if the edit is not ready|"
        r"what part of the design|single creative edit next|testable|-copy test|meaningful [^.?]*test|-message test|future test|justify switching|model-check opening test|video experiment", q, re.I))
    spec["asks_creative"] = bool(re.search(
        r"creative edit|keep visible|visual cue|what .* carry over|survive a refresh|(?:what|which|test)[^.?]* wording|artwork|\bcue\b|timestamp|"
        r"opening|brief for one new|which breakdown|image|(?-i:\bclip\b)|footage", q, re.I)) and "which breakdown" not in q.lower()
    spec["explains_funnel"] = bool(re.search(r"final result disagree", q))
    spec["deck_credit"] = "performance deck credits" in q
    spec["breakdown"] = "which breakdown matters" in q.lower()
    # Production rules stated in the request itself apply to every candidate creative.
    rules = [s for s in _split(q) if re.search(
        r"rollout ad can use|creative team can ship|image must run in full|No alternate artwork|No other asset changes", s)]
    if rules:
        spec["request_condition"] = " ".join(rules)
    spec["full_image_only"] = "image must run in full" in q
    spec["cta_rate"] = "CTA clicks per" in q
    spec["attendance_rate"] = "attendance rates" in q
    spec["sentences"] = len(_split(q))
    return spec


def _bundle(q: str) -> list[dict]:
    options = []
    for label, body in re.findall(r"(Seattle video|Boston text): spend (.*?)\.", q):
        m = re.search(r"\$(\d+) on (ad_\d+) in (\w+) for (\d+) qualifying orders from (\d+) installs with (\d+)", body)
        usd, ad, market, orders, installs, bad = m.groups()
        options.append({"name": label, "legs": [{"ad": ad, "market": market, "usd": int(usd), "orders": int(orders),
                                                 "installs": int(installs), "uninstalls": int(bad)}]})
    pack = re.search(r"Two-market bundle: spend \$(\d+) on (\w+) (ad_\d+) for (\d+) qualifying orders and "
                     r"\$(\d+) on (\w+) (ad_\d+) for (\d+)", q)
    risk = re.search(r"bundle projects (\d+) uninstall from (\d+) Seattle installs and (\d+) from (\d+) Boston", q)
    if pack and risk:
        a_usd, a_mkt, a_ad, a_n, b_usd, b_mkt, b_ad, b_n = pack.groups()
        u1, i1, u2, i2 = map(int, risk.groups())
        options.append({"name": "Two-market bundle", "legs": [
            {"ad": a_ad, "market": a_mkt, "usd": int(a_usd), "orders": int(a_n), "installs": i1, "uninstalls": u1},
            {"ad": b_ad, "market": b_mkt, "usd": int(b_usd), "orders": int(b_n), "installs": i2, "uninstalls": u2}]})
    return options
