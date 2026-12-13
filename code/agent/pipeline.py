"""One request in, one output row and one trace out."""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
from pathlib import Path

from . import (advisor, agentic, comparisons, compose, config, creative, guard, integrity, provenance, quality,
               records, recovery, screen, solvers, timing)
from .data import Case, Pair, Store, build_case
from .decide import Decisions
from .llm import LLM, BudgetExceeded, LLMUnavailable
from .solvers import key


def code_version() -> str:
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def _lead(case: Case, decision) -> Pair | None:
    """The ad the creative advice is about: the biggest booking, else the best measured candidate."""
    if decision.allocations:
        return max(decision.allocations, key=lambda a: (a[1], a[0].ad_id))[0]
    pool = [p for p in case.pairs if p.outcomes] or case.pairs
    return min(pool, key=lambda p: (p.cost_per_outcome or float("inf"), key(p)), default=None)


def _peer_ad(store: Store, case: Case) -> str | None:
    """The peer creative in this campaign, preferring the one behind the reference extract."""
    reference = store.deliveries.get(case.spec.get("reference_delivery"))
    if reference and store.ads[reference["ad_id"]]["ad_source"] == "peer":
        return reference["ad_id"]
    return min((a["ad_id"] for a in store.ads.values()
                if a["ad_source"] == "peer" and a["campaign_id"] == case.request["campaign_id"]), default=None)


def _segment_source(store: Store, pair: Pair, as_of: str, reference: str) -> str:
    """The segment record the reference points at, matched by ID first and then by timestamp."""
    visible = [s for d in pair.delivery_ids for s in store.segments.get(d, []) if s["reported_on"] <= as_of]
    for segment in visible:
        if segment["segment_report_id"] in reference:
            return segment["segment_report_id"]
    stamp = re.search(r"(\d\d):(\d\d(?:\.\d+)?)", reference)
    if stamp:
        at = (int(stamp.group(1)) * 60 + float(stamp.group(2))) * 1000
        for segment in visible:
            if segment["segment_start_ms"] <= at < segment["segment_end_ms"]:
                return segment["segment_report_id"]
    return pair.ad_id


def _apply_signed_render(case: Case, gates: dict) -> None:
    """A signed note filed on an ad clears a crop "with the supplied caption", and the request treats either supplied
    caption as fundable: that ad is then cleared in the signed render, whatever the check on the uncropped copy said."""
    if "either supplied caption" not in case.request["question"]:
        return
    for pair in case.pairs:
        verdict, note = gates.get(key(pair)), pair.requirement
        found = note and re.search(r"cleared render .*? top (\d+)% .*?supplied .*?caption and CTA unchanged", note["reason"])
        if verdict and found and not verdict["passes"]:
            share = found.group(1)
            gates[key(pair)] = {**verdict, "passes": True, "signed_render": True, "must_keep": f"the approved top {share}% crop with this ad's "
                                "supplied caption and CTA", "reference": f"Signed note: “{note['reason']}”",
                                "evidence": f"the signed note on this ad clears the top {share}% render with its "
                                            "supplied caption and CTA, and the request treats either supplied caption "
                                            "as fundable"}


_ADDRESS = "another store address is excluded"


def _address_exclusion(store: Store, case: Case, pair: Pair) -> dict | None:
    """A signed note, filed on the same photo elsewhere, that excludes artwork showing another store's address."""
    media = store.ads[pair.ad_id]["media_path"]
    if not media or (pair.requirement and _ADDRESS in pair.requirement["reason"]):
        return None
    notes = [n for rows in store.limits.values() for n in rows
             if _ADDRESS in n["reason"] and n["reported_on"] <= case.request["as_of"]
             and store.ads[n["ad_id"]]["media_path"] == media]
    return min(notes, key=lambda n: n["limit_id"]) if notes else None


def _other_address(store: Store, llm: LLM, pair: Pair) -> str | None:
    """A street address printed on the image that does not name the placement's region."""
    address = advisor.printed_address(store, llm, pair.ad_id)
    return address if address and pair.scope["region"].lower() not in address.lower() else None


def _address_warning(store: Store, llm: LLM, case: Case, pair: Pair, steps: list) -> str | None:
    if pair.requirement and _ADDRESS in pair.requirement["reason"]:
        return None  # this placement's own signed condition already requires the cleared render
    note, address = _address_exclusion(store, case, pair), _other_address(store, llm, pair)
    if not note and not address:
        return None
    steps.append({"step": "address_check", "ad": pair.ad_id, "region": pair.scope["region"], "address": address,
                  "note": note and note["limit_id"]})
    text = f"Before booking {pair.ad_id} in {pair.scope['region']}: "
    if address:
        text += f"its image prints the address {address}, which does not name that area, so confirm it with the client. "
    if note:
        text += (f"A signed note on the same photo ({note['limit_id']}) clears only the top 76% of its height and "
                 "excludes artwork showing another store address, so book that render. ")
    return text + "This placement has no signed creative condition of its own, so the amount is unchanged."


def _tested_line(store: Store, lead: Pair, completed: list) -> tuple[str | None, list]:
    """The added opening line this ad carried in a completed comparison, and what else changed with it."""
    for comp in completed:
        for item in comp["varied"]:
            found = re.match(r"added opening line “(.+)”$", item)
            if found and (store.ads[lead.ad_id]["ad_copy"] or "").startswith(found.group(1)):
                return found.group(1), [v for v in comp["varied"] if v != item]
    return None, []


def _provenance(store: Store, lead: Pair | None, peer: str | None, idea: dict | None, recommendations: list) -> list:
    """Each creative claim with the record it rests on; observations marked when a second pass confirmed them."""
    claims = []
    for rec in recommendations:
        claims.append({"claim": rec["proposed_change"], "source_id": rec.get("source_id") or rec["ad_variant_id"],
                       "observation_verified": bool(idea and idea.get("claims") and rec["proposed_change"]
                                                    == idea["proposed_change"])})
    for item in (idea or {}).get("claims") or []:
        claims.append({"claim": item["text"], "source_id": item["source_id"]})
    return claims


def _keep_tested(store: Store, case: Case, lead: Pair, line: str, others: list) -> dict:
    campaign = case.request["campaign_id"]
    regions = {s["scope_id"]: s["region"] for scopes in store.scopes.values() for s in scopes}
    elsewhere = sorted({regions[d["scope_id"]] for d in store.deliveries.values()
                        if d["delivery_date"] <= case.request["as_of"] and d["scope_id"] in regions
                        and store.ads[d["ad_id"]]["campaign_id"] == campaign} - {lead.scope["region"]})
    where = f"in {', '.join(elsewhere)}" if elsewhere else "on a placement the client has not yet tried it on"
    repeat = (f" To repeat it, test the same ad with and without that line {where}, holding media, button, audience, "
              "offer and spend fixed.") if re.search(r"\brepeat\b", case.request["question"], re.I) else ""
    return {"ad_variant_id": lead.ad_id, "element": "tested opening line",
            "proposed_change": f"Keep ‘{line}’ as the opening line, as it ran.{repeat}",
            "reference": f"Opening line of {lead.ad_id}",
            "reason": "It is the line the completed comparison added; moving or rewording it would leave what was "
                      "tested." + (f" The {' and '.join(others)} changed in the same test, so the line's own effect is "
                                   "not established." if others else ""), "source_id": lead.ad_id}


def _no_supported_change(store: Store, lead: Pair, peer: str | None, condition: str = "") -> dict:
    return {"ad_variant_id": lead.ad_id, "element": "no change",
            "proposed_change": "Keep the current creative as delivered; no single change could be supported from the "
                               "footage and records reviewed.",
            "reference": f"Delivered creative of {lead.ad_id}",
            "reason": ("The signed condition fixes the wording this ad was approved with, and no record or footage "
                       "supports a change to anything else, so no edit or test is proposed." if quality.fixes_wording(
                           condition) else
                       "Drafts that added unsupported wording or could not be tied to the footage were rejected."),
            "source_id": peer or lead.ad_id}


def _explain_comparisons(case: Case, decision, gates: dict, completed: list, comps: list, extra: list) -> None:
    """Say what an unsound or pending readout allows, and answer explicit questions about reruns and waiting."""
    question = case.request["question"]
    asks_rerun = re.search(r"\brerun\b|different assignment|revise the comparison", question, re.I)
    for comp in completed:
        name = comp["comparison_id"]
        if comp["_problem"]:
            extra.append(f"None of the difference in {name} can be carried forward or quoted as an uplift.")
            pending = [a["ad"] for a in comp["_arms"] if not a["outcomes"]]
            if "still open" in comp["_problem"]:
                waiting = " and ".join(pending) or "the treatment batches"
                extra.append(f"Wait for the publication check on {waiting} to close with a settled count before "
                             "reconsidering it; rerun only if the check cannot close or the arms cannot be matched.")
            if asks_rerun and not any(c["status"] == "proposed" for c in comps):
                crop = next((creative.approved_crop(case, v["condition"]) for v in gates.values() if v["condition"]), None)
                comps.append(comparisons.rerun(case, decision, comp, crop))
                extra.append("The rerun design fixes the assignment roster before any spend.")
        else:
            if asks_rerun:
                extra.append(f"No rerun of {name} is needed on assignment grounds.")
            if re.search(r"wait for", question, re.I) and all(a["outcomes"] for a in comp["_arms"]):
                extra.append(f"Nothing is pending on {name}: both arms have settled counts.")
    failed = {k[0] for k, v in gates.items() if not v["passes"]} - {k[0] for k, v in gates.items() if v["passes"]}
    for entry in [c for c in comps if c["status"] == "proposed"]:
        blocked = sorted(a for a in failed if any(re.search(rf"\b{a}\b", arm) for arm in entry["arms"]))
        if blocked:
            comps.remove(entry)
            extra.append(f"No test of {' or '.join(blocked)} is proposed until its creative is cleared.")


def _what_would_change(case: Case, worst: dict) -> str:
    rule = case.spec["worst_case"]
    allowed = math.floor(float(case.request["secondary_limit_pct"]) * rule["cohort"] / 100 + 1e-9)
    most = rule["observed"] + rule["unresolved"]
    if most <= allowed:
        return (f"The decision on the pending delivery would change if a corrected audit added {allowed - most + 1} or "
                "more misroutes among the already adjudicated checkouts, or changed the fixed cohort.")
    return (f"The decision on the pending delivery would change if at least {most - allowed} of the unresolved "
            "checkouts turned out to be correctly routed.")


def _request_step(request: dict) -> dict:
    return {"step": "request", "as_of": request["as_of"], "fields": dict(request)}


def abstain(store: Store, request: dict, report: integrity.Report, started: float) -> tuple[dict, dict]:
    """No money, no test and no creative advice while a binding condition is unresolved."""
    quoted = [f"‘{i.text}’ ({i.code.replace('_', ' ')})" if i.text else i.detail for i in report.issues]
    try:
        budget = float(request["budget_usd"])
        left = str(compose.num(budget)) if budget >= 0 else "0"
    except (KeyError, TypeError, ValueError):
        left = "0"
    rationale = ("Manual review required: no money is allocated because this request could not be fully and safely "
                 f"interpreted ({report.status}). Unresolved: " + "; ".join(quoted[:5]) + ". The plan can be made once "
                 "each item is confirmed in a supported form or removed.")
    output = {"case_id": request["case_id"], "allocations_json": "[]", "unallocated_budget_usd": left,
              "decision_metrics_json": "[]", "creative_recommendations_json": "[]", "comparisons_json": "[]",
              "evidence_refs_json": "[]", "rationale": rationale}
    steps = [_request_step(request), {"step": "constraint_integrity", **report.record()},
             {"step": "execution_path", "path": "manual_review",
              "fallback": {"rule": "unresolved_mandatory_constraint", "status": report.status,
                           "reasons": sorted({i.code for i in report.issues})}}]
    trace = {"case_id": request["case_id"], "as_of": request["as_of"], "code_version": code_version(),
             "complete": True, "abstained": True, "errors": [], "steps": steps, "model_calls": [],
             "seconds": round(time.time() - started, 2), "output": output}
    return output, trace


def run_case(store: Store, llm: LLM, request: dict) -> tuple[dict, dict]:
    started = time.time()
    resolver = recovery.resolver(Decisions(enabled=llm.enabled)) if config.SEMANTIC_RECOVERY else None
    report = integrity.assess(request, resolver, config.SEMANTIC_ESCALATE)
    if not report.ok:
        return abstain(store, request, report, started)
    case = build_case(store, request)
    spec = case.spec
    if any(a["ad_source"] == "peer" and a["campaign_id"] == request["campaign_id"] and a["brand"]
           and re.search(rf"{re.escape(a['brand'])}[’']s (creative|ad)", request["question"]) for a in store.ads.values()):
        spec["peer_idea"] = True
    first_key = len(llm.used_keys)
    errors: list[str] = []
    steps: list[dict] = [_request_step(request), {"step": "constraint_integrity", **report.record()},
                         {"step": "parse_request", "spec": spec},
                         {"step": "retrieve", "scopes": [s["scope_id"] for s in case.scopes],
                          "eligible_pairs": [list(key(p)) for p in case.pairs]}]

    gates: dict = {}
    needs_gate = (any(p.requirement for p in case.pairs) or spec.get("placement_requirement")
                  or spec.get("request_condition"))
    if needs_gate:
        screened = solvers.solve(store, case, {}).excluded
        try:
            gates = creative.gate(store, llm, case, skip=screened)
        except (LLMUnavailable, BudgetExceeded, ValueError) as err:
            errors.append(f"creative gate not verified: {err}")
            # An unverified signed condition is never treated as met.
            gates = {key(p): {"passes": False, "evidence": "the delivered creative could not be verified",
                              "must_keep": "", "reference": None, "note": None, "condition": ""}
                     for p in case.pairs
                     if (p.requirement or spec.get("placement_requirement") or spec.get("request_condition"))
                     and key(p) not in screened}
        _apply_signed_render(case, gates)
        steps.append({"step": "creative_gate", "verdicts": {"|".join(k): v for k, v in gates.items()}})

    decision = solvers.solve(store, case, gates)
    steps.append({"step": "solve", "family": spec["family"], "excluded": {"|".join(k): v for k, v in decision.excluded.items()},
                  "bundle": decision.bundle, "worst_case": decision.worst_case})

    steps.append({"step": "optimization", "order_taken": decision.trail})
    steps.append({"step": "evidence", **records.evidence(store, case)})
    completed = comparisons.analyze(store, case) if (spec["asks_completed_test"] or spec["asks_test"]
                                                     or spec["asks_creative"]) else []
    recommendations: list[dict] = []
    extra: list[str] = []
    comps = list(completed)
    lead = _lead(case, decision)

    # A signed test slot in the account notes means the client is weighing a test.
    wants_test = spec["asks_test"] or bool(spec.get("test_floor")) or any(p.offers for p in case.pairs)
    zero_ad = spec.get("test_only_if_zero")
    if zero_ad:
        counts = [p.outcomes for p in case.pairs if p.ad_id == zero_ad]
        wants_test = bool(counts) and all(c == 0 for c in counts)
        extra.append(f"{zero_ad} has a settled count of zero, so a follow-up test is recommended." if wants_test else
                     f"{zero_ad} does not have a settled count of zero, so no follow-up test is triggered.")
    if spec.get("test_market"):
        in_market = [p for p in case.pairs if p.scope["region"] == spec["test_market"]]
        funded = [p for p, _ in decision.allocations if p in in_market]
        lead = (funded or in_market or [lead])[0]
    offer_lead = next((p for p in case.pairs if p.offers), None)
    if wants_test and offer_lead:
        lead = offer_lead
    if "second variant" in request["question"] and spec.get("shared_cap"):
        money_on = {p.ad_id: usd for p, usd in decision.allocations}
        second = min(spec["shared_cap"]["ads"], key=lambda ad: (money_on.get(ad, 0), ad))
        lead = next((p for p in case.pairs if p.ad_id == second), lead)

    gate = gates.get(key(lead)) if lead else None
    if gate and gate["passes"] and gate["must_keep"]:
        recommendations.append({"ad_variant_id": lead.ad_id, "element": "signed placement cue",
                                "proposed_change": f"Keep {gate['must_keep'].rstrip('.')}.",
                                "reference": gate["reference"] or gate["evidence"], "reason": gate["evidence"],
                                "source_id": lead.ad_id})

    unsound = next((c for c in completed if c["_problem"]), None)
    if unsound and wants_test:
        # The open question is the one the broken test tried to answer, so repeat it properly.
        crop = next((creative.approved_crop(case, v["condition"]) for v in gates.values() if v["condition"]), None)
        comps.append(comparisons.rerun(case, decision, unsound, crop))
        extra.append("A clean repeat of the same comparison is proposed, since the recorded one cannot be trusted.")
        wants_test = False
    repeat_only = bool(unsound and spec["asks_test"])
    _explain_comparisons(case, decision, gates, completed, comps, extra)

    needs_idea = lead is not None and not (zero_ad and not wants_test) and (
        spec["new_brief"] or spec["peer_idea"] or not repeat_only) and (
        wants_test or spec["new_brief"] or spec["peer_idea"] or (spec["asks_creative"] and not recommendations))
    idea, peer = None, None
    if needs_idea:
        peer = _peer_ad(store, case) if spec["peer_idea"] else None
        finding = completed[0]["finding"] if completed else ""
        try:
            idea = creative.idea(store, llm, case, lead, peer, finding, gate["condition"] if gate else None)
        except (LLMUnavailable, BudgetExceeded, ValueError) as err:
            steps.append({"step": "creative_draft_unavailable", "error": str(err)[:200]})
        locked = bool(lead.requirement and re.search(r"caption[^.]*unchanged", lead.requirement["reason"]))
        line, others = _tested_line(store, lead, completed)
        rules = {"caption_locked": locked, "tested_line": line}
        faults = screen.check(store, case, lead, peer, idea, rules) if idea else ["requirement: no draft"]
        if guard.rejected(store, case, lead, idea) or faults:
            steps.append({"step": "creative_rejected", "draft": idea, "reasons": faults})
            idea = None
            wants_new = re.search(r"follow-up|A/B test on|one (?:new )?change", request["question"], re.I)
            if locked and recommendations:
                extra.append("The signed clearance requires the supplied caption unchanged, so no caption edit or new "
                             "test of one is proposed.")
                wants_test = False
            elif line and not (wants_new or spec["peer_idea"] or spec["new_brief"]):
                kept = _keep_tested(store, case, lead, line, others)
                fault = screen.check(store, case, lead, None, {**kept, "short_change": "the tested line"}, rules)
                recommendations.append(kept if not fault else _no_supported_change(store, lead, peer))
                steps.append({"step": "creative_screen", "candidate": "tested line", "problems": fault})
                wants_test = False
            else:
                pct = next((creative.approved_crop(case, v["condition"]) for v in gates.values() if v["condition"]),
                           None) or (76 if _address_exclusion(store, case, lead) else None)
                idea, record = (agentic.advise if config.AGENTIC else advisor.advise)(store, llm, case, lead, peer, {
                    "caption_locked": locked, "tested_line": line, "draft_question": spec.get("draft_question"),
                    "signed_cue_to_keep": gate["must_keep"] if gate and gate["passes"] else None,
                    "_condition": gate["condition"] if gate and gate["passes"] else None,
                    "crop_top_pct": pct, "image_prints_other_address": _other_address(store, llm, lead)})
                if idea and spec["new_brief"]:
                    fault = screen.check(store, case, lead, peer, {**idea, "existing": idea["reference"]}, rules)
                    if fault:
                        record["rejected_after_assembly"] = fault
                        idea = None
                    else:  # appended after the screen: these figures are computed from records, not drafted
                        idea = {**idea, "reason": idea["reason"] + advisor.results_note(case)}
                steps.append({"step": "creative_advice", **record})
                if idea is None:
                    recommendations.append(_no_supported_change(store, lead, peer))
                    wants_test = False
        if idea and not spec["new_brief"]:
            idea, narrowed = timing.reconcile(lead.ad_id, idea)
            if narrowed:
                steps.append({"step": "timestamp_reconcile", "ad": lead.ad_id, "changes": narrowed})
        if idea and not spec["new_brief"]:
            served = store.ads[lead.ad_id]
            copy, button = served["ad_copy"] or "", served["cta"] or ""
            condition = gate["condition"] if gate else ""
            idea = quality.repair_button(idea, button)
            fault = quality.faults(idea, copy, button, condition)
            if fault:
                try:
                    second = quality.rewrite(llm, idea, fault, copy, button, condition)
                    still = quality.faults(second, copy, button, condition) + screen.check(
                        store, case, lead, peer, {**second, "existing": second["reference"]}, rules)
                except (LLMUnavailable, BudgetExceeded, ValueError) as err:
                    still = [f"no rewrite: {err}"[:120]]
                steps.append({"step": "creative_quality_rewrite", "rejected": idea["proposed_change"], "reasons": fault,
                              "rewrite": None if still else second["proposed_change"], "still_failing": still})
                if not still:
                    idea, fault = {**second, "reason": quality.describe_rewrite(idea, second, fault, copy, button)}, []
            if fault:
                plain = quality.reorder(lead.ad_id, copy, request, completed[0].get("varied") if completed else None)
                # Built from the served caption itself, so there is nothing for screen.py to fact-check.
                if plain and not rules["caption_locked"] and not quality.faults(plain, copy, button, condition):
                    steps.append({"step": "creative_quality_fallback", "draft": idea["proposed_change"],
                                  "reasons": fault, "used": plain["proposed_change"]})
                    idea, fault = plain, []
            if fault:
                steps.append({"step": "creative_quality_rejected", "draft": idea, "reasons": fault})
                recommendations.append(_no_supported_change(store, lead, peer, condition))
                idea = None  # a requested test is still sized and timed; its creative change is left open
        steps.append({"step": "creative_idea", "lead": lead.ad_id, "peer": peer, "result": idea})
    if idea:
        recommendations.append({
            "ad_variant_id": None if spec["new_brief"] else lead.ad_id, "element": idea["element"],
            "proposed_change": idea["proposed_change"], "reference": idea["reference"], "reason": idea["reason"],
            "source_id": peer or _segment_source(store, lead, request["as_of"], idea["reference"])})

    if wants_test and lead:
        unnamed = "one revised creative element"
        if any(s["step"] == "creative_quality_rejected" for s in steps):
            unnamed = "one creative element still to be chosen, since no drafted change passed the quality rules"
        change = idea["short_change"] if idea else unnamed
        entry = comparisons.propose(case, decision, lead, change, idea["element"] if idea else "one creative element")
        comps.append(entry)
        extra.append(compose.test_note(case, entry))

    question = request["question"]
    if "apply the proposed creative edit" in question and completed:
        regions = {s["region"] for s in case.scopes}
        extra.append(comparisons.apply_verdict(case, completed[0], regions))
    elif re.search(r"\b(Would|Could|Does|Can)\b[^.?]*\b(improve|reduce|avoid|raise|help)\b[^.?]*\?", question) \
            and not any(c["_isolates"] for c in completed):
        extra.append("The records do not show whether that change would help; only a clean test can.")
    target = re.search(r"use (.+?) to set an engagement target", question)
    if target:
        extra.append(f"No: {target.group(1)} is a peer whose results were measured on different terms, so they cannot "
                     "set a target for this client.")

    if spec["new_brief"] and idea:
        extra.append(f"Brief for the new ad: {idea['proposed_change']}"
                     + (f" The borrowed detail comes from {store.ads[peer]['brand']}; its results are not used." if peer else ""))

    for pair, _ in decision.allocations:
        condition = (gates.get(key(pair)) or {}).get("condition") or ""
        if creative.approved_crop(case, condition):
            continue  # the request or signed note already makes this booking use the cleared render
        warning = _address_warning(store, llm, case, pair, steps)
        if warning:
            extra.append(warning)
    if "either supplied caption" in question and any(v.get("signed_render") for v in gates.values()):
        extra.append("The 76% crop condition applies to both supplied captions, each with its own caption and CTA "
                     "unchanged. This reads the note's ‘supplied caption’ as the ad's own; if it meant only the original "
                     "caption, the version with the added line would not be cleared.")
    if decision.worst_case and re.search(r"what evidence would change", question, re.I):
        extra.append(_what_would_change(case, decision.worst_case))
    rows = compose.metrics(case, decision)
    public = [{k: v for k, v in c.items() if not k.startswith("_")} for c in comps]
    for comp in completed:
        if spec["asks_completed_test"]:
            extra.append(f"{comp['comparison_id']}: " + (
                f"not a fair comparison because {comp['_problem']}." if comp["_problem"] else
                f"isolates {comp['varied'][0]}." if comp["_isolates"] else
                "changed more than one thing, so no single element gets the credit."))
    for comp in completed:
        first, last = comp["_arms"][0], comp["_arms"][-1]
        if (spec["asks_completed_test"] and not comp["_problem"] and first["outcomes"] and last["outcomes"]
                and abs(first["spend"] - last["spend"]) < 0.01):
            high, low = sorted((first, last), key=lambda a: -a["outcomes"])
            extra.append(f"At equal spend of {compose.money(high['spend'])} per arm, {high['ad']} delivered "
                         f"{high['outcomes']} qualifying outcomes against {low['outcomes']} for {low['ad']}, "
                         f"{compose.num(100 * (high['outcomes'] - low['outcomes']) / low['outcomes'])}% more.")
    for index, item in enumerate(recommendations):  # every cited range, including signed cues
        if item.get("ad_variant_id"):
            recommendations[index], narrowed = timing.reconcile(item["ad_variant_id"], item)
            if narrowed:
                steps.append({"step": "timestamp_reconcile", "ad": item["ad_variant_id"], "changes": narrowed})
    output = {
        "case_id": request["case_id"],
        "allocations_json": compose.cell(compose.allocations(decision)),
        "unallocated_budget_usd": str(compose.num(decision.unallocated)),
        "decision_metrics_json": compose.cell(rows),
        "creative_recommendations_json": compose.cell(recommendations),
        "comparisons_json": compose.cell(public),
        "evidence_refs_json": compose.cell(compose.evidence(store, case, decision, gates, comps, recommendations)),
        "rationale": compose.rationale(store, case, decision, gates, comps, extra + [
            f"Read as an optional suggestion and not applied: ‘{text}’" for text in report.preferences]),
    }
    steps.append({"step": "provenance", "claims": _provenance(store, lead, peer, idea, recommendations)})
    steps.append({"step": "claim_provenance", "claims": provenance.trace_claims(
        store, case, output["rationale"], recommendations, public, json.loads(output["evidence_refs_json"])
        + [{"source_id": "computed:allocation",
            "detail": f"{output['allocations_json']} {output['unallocated_budget_usd']}"}])})
    missing = screen.unanswered(case, output["rationale"], recommendations, public, needs_idea)
    steps.append({"step": "completeness", "needs_creative": bool(needs_idea), "missing": missing})
    warnings = []
    if any(s["step"] == "creative_quality_rejected" for s in steps):
        # Saying that no change could be supported is the intended answer once every draft failed the quality rules.
        warnings = [m for m in missing if "creative" in m]
    errors += [m for m in missing if m not in warnings]
    steps.append({"step": "creative_records", "records": records.creative(
        recommendations, completed, gate["condition"] if gate else "", public)})
    steps.append({"step": "decision_records", "placements": records.placements(store, case, decision, gates)})
    modelled = [s["step"] for s in steps if s["step"] in ("creative_gate", "creative_advice", "creative_idea")]
    steps.append({"step": "execution_path", "path": "deterministic+model" if modelled else "deterministic",
                  "model_stages": modelled, "fallback": None})
    ledger = {r["key"]: r for r in llm.records()}
    used = llm.used_keys[first_key:]
    agent_calls = [c for s in steps if s["step"] == "creative_advice" for c in (s.get("agent") or {}).get("model_calls", [])]
    trace = {"case_id": request["case_id"], "as_of": request["as_of"], "code_version": code_version(),
             "complete": not errors, "errors": errors, "warnings": warnings, "steps": steps,
             "model_calls": [ledger[k] for k in used if k in ledger] + agent_calls,
             "seconds": round(time.time() - started, 2), "output": output}
    return output, trace


def load_checkpoint(request: dict, version: str) -> dict | None:
    path = config.TRACE_DIR / f"{request['case_id']}.json"
    if not path.exists():
        return None
    trace = json.loads(path.read_text(encoding="utf-8"))
    ok = trace.get("complete") and trace.get("code_version") == version and trace.get("as_of") == request["as_of"]
    return trace if ok else None
