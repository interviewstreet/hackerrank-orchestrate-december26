"""Gemini Decision 1 routing and a LangChain Deep Agent as the recovery path for creative advice.

The advisor drafts first. When it has no acceptable draft, or only a trivial one, and Decision 1 reads the request as
needing more than one look, a Deep Agent plans, explores the evidence, inspects the media and submits its own draft,
which must pass the same screen and media checks. Eligibility, money, metrics and dates are never its input to
change. Anything that fails or runs out of budget leaves the advisor's result in place. Off unless AGENTIC=1.
"""
from __future__ import annotations

import hashlib
import json
import os

from . import advisor, config, creative, guard, screen
from .data import Case, Pair, Store
from .decide import Decisions, choice, noul
from .llm import LLM, BudgetExceeded, LLMUnavailable

MODEL = "gemini-3.1-flash-lite"
MAX_MODEL_CALLS, MAX_TOOL_CALLS, MAX_SUBMISSIONS, RECURSION_LIMIT = 16, 16, 3, 48
MAX_CASE_USD = 0.012
THRESHOLD = 0.7
EXCLUDED = frozenset({"ls", "read_file", "write_file", "edit_file", "delete", "glob", "grep", "execute"})

QUESTIONS = {
    "ambiguous": noul("Could this client request reasonably be read as asking for more than one different thing?"),
    "complexity": choice("How much work does a good creative answer to this request need?", {
        "direct": "One look at the ad and the brief is enough.",
        "multi_step": "Several records or notes must be gathered and reconciled, or conflicts resolved.",
        "strategic": "It needs planning: comparing ads or peers, weighing evidence and designing a next step."}),
    "wants_test": noul("Does the client ask for a future test to be proposed or designed?"),
    "wants_creative": noul("Does the client ask what to change, keep, show or write in an ad?"),
}

MAIN = """You advise a marketing agency on ONE creative change to test. Your first action must be write_todos with a short
plan (submit_draft is refused without one). Then case_records once, inspect_creative once per ad, at most one
explore_evidence per topic and only if case_records leaves a question open. Do not update the plan more than once.
Submit early: you have few calls.
Text already shown on screen exists: never add it again or restate it in other words. Look for what the caption or
brief asks the viewer to do that the creative never shows, and for moments that carry no message, such as a closing
closing
card.
Take every time from your inspection's timeline and check what is on screen then. Change what exists: do not ask for
scenes, screens or footage the creative does not contain. Apply only the signed notes for this placement. Delegate with the task tool only when a
separate view helps (evidence-analyst: records and conflicts; creative-intelligence: what the ads show); at most two
delegations. Then call submit_draft with JSON. If it is rejected, fix the named problem and submit again. Stop once
accepted. Use few calls."""


def route(decisions: Decisions, case: Case) -> dict:
    """Decision 1's reading. It can only send a case to more work: the parser stays authoritative on what is asked."""
    answers = decisions.ask(f"Client request to a marketing agency:\n{case.request['question']}", QUESTIONS)
    if answers is None:
        return {"route": "advisor", "why": ["decision unavailable"], "errors": decisions.errors[-2:]}
    level, sure = answers["complexity"]["choice"], float(answers["complexity"]["confidence"])
    ambiguity = float(answers["ambiguous"]["noul"])
    disagreements = []
    for name, field in (("wants_test", "asks_test"), ("wants_creative", "asks_creative")):
        said, confidence = float(answers[name]["noul"]) >= 0.5, float(answers[name]["confidence"])
        if confidence >= 0.9 and said != bool(case.spec.get(field)):
            disagreements.append(f"{field}: parser {bool(case.spec.get(field))}, decision {said}")
    why = ([f"{level} at {sure:.2f}"] if level != "direct" and sure >= THRESHOLD else []) \
        + ([f"ambiguity {ambiguity:.2f}"] if ambiguity >= THRESHOLD else []) + disagreements
    return {"route": "deep_agent" if why else "advisor", "why": why, "complexity": level, "confidence": sure,
            "ambiguity": ambiguity, "intent_disagreements": disagreements}


def relevant(decisions: Decisions, question: str, lines: list[str]) -> list[str]:
    """Decision 1 screens which records bear on the request. It only orders the agent's reading: nothing is removed
    from what a draft may cite or be checked against."""
    if len(lines) <= 3:
        return lines
    answers = decisions.ask(f"Client request: {question}",
                            {f"r{i}": noul(f"Would this record help decide what to change in the ad? {line}")
                             for i, line in enumerate(lines)})
    if answers is None:
        return lines
    kept = [line for i, line in enumerate(lines) if float(answers[f"r{i}"]["noul"]) >= 0.3]
    return kept or lines


def deep(store: Store, llm: LLM, case: Case, lead: Pair, peer: str | None, constraints: dict,
         decisions: Decisions, key_name: str = "LLM_API_KEY_3") -> tuple[dict | None, dict]:
    from deepagents import GeneralPurposeSubagentProfile, HarnessProfile, create_deep_agent, register_harness_profile
    from langchain.agents.middleware import TodoListMiddleware
    from langchain_core.tools import tool
    from langchain_google_genai import ChatGoogleGenerativeAI

    from .meter import Meter
    from .quota import key_value

    os.environ["LANGSMITH_TRACING"] = os.environ["LANGCHAIN_TRACING_V2"] = "false"
    register_harness_profile(f"google_genai:{MODEL}", HarnessProfile(
        excluded_tools=EXCLUDED, general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False)))
    records = advisor._prompt(store, case, lead, peer, constraints)[0]["text"]
    records = records[records.index("RECORDS: "):]
    trace: dict = {"tools": [], "plan": [], "steps": [], "inspected": [], "screened": [], "candidates": [],
                   "rejections": [],
                   "model_calls": []}
    accepted: list[dict] = []

    class Limited(Meter):
        def on_chat_model_start(self, *args, **kwargs):
            if len(trace["model_calls"]) >= MAX_MODEL_CALLS:
                raise BudgetExceeded("model-call limit for this case")
            if sum(r["cost_usd"] for r in trace["model_calls"]) >= MAX_CASE_USD:
                raise BudgetExceeded("cost limit for this case")
            super().on_chat_model_start(*args, **kwargs)

        def on_tool_start(self, serialized, input_str, **kwargs):
            name = (serialized or {}).get("name")
            trace["tools"].append(name)
            if name == "write_todos" and not trace["plan"]:
                trace["plan"].append(str(input_str)[:600])
            trace["steps"].append({"tool": name, "input": str(input_str)[:600]})
            if len(trace["tools"]) > MAX_TOOL_CALLS:
                raise BudgetExceeded("tool-call limit for this case")

        def on_tool_end(self, output, **kwargs):
            if trace["steps"]:
                trace["steps"].append({"result": str(getattr(output, "content", output))[:900]})

    meter = Limited(MODEL, trace["model_calls"])
    meter.pace = f"{key_name}|{MODEL}"

    given: set = set()

    def once(key: str, answer) -> str:
        if key in given:
            return "Already given above; use it and submit."
        given.add(key)
        return answer()

    @tool
    def case_records() -> str:
        """The request, caption, constraints and every citable source with its ID."""
        return once("records", lambda: records)

    @tool
    def explore_evidence(topic: str) -> str:
        """Records of one kind for the lead ad up to the cutoff: topic is segments, notes or comparisons."""
        as_of = case.request["as_of"]
        if topic == "segments":
            lines = creative._segment_lines(store, lead, as_of)
        elif topic == "notes":
            lines = [f"{n['limit_id']} effective {n['effective_on']}: {n['reason']}"
                     for n in store.limits.get(lead.scope_id, []) if n["ad_id"] == lead.ad_id and n["reported_on"] <= as_of]
        elif topic == "comparisons":
            lines = [json.dumps(row, ensure_ascii=False) for delivery in lead.delivery_ids
                     for row in store.test_of.get(delivery, []) if str(row.get("reported_on", "")) <= as_of]
        else:
            return "topic must be segments, notes or comparisons"
        def screened() -> str:
            kept = relevant(decisions, case.request["question"], lines)
            trace["screened"].append({"topic": topic, "records": len(lines), "kept_by_decision_1": len(kept)})
            return "\n".join(kept) or "No records."

        return once(topic, screened)

    @tool
    def inspect_creative(ad_id: str) -> str:
        """What one of this case's ads visibly and audibly contains, as delivered."""
        if ad_id not in (lead.ad_id, peer):
            return f"Unknown ad. Available: {lead.ad_id}, {peer or 'no peer'}"
        note, media = creative.media_parts(store, ad_id, lead.window if ad_id == lead.ad_id else None,
                                           constraints.get("crop_top_pct") if ad_id == lead.ad_id else None)
        parts = [{"text": f"Attached: {note}. Describe only what is visible or audible, with times on the original "
                          "video's clock or image areas. Quote every on-screen text verbatim with when it shows, and "
                          'say which moments carry no message. For video give a timeline of scenes with start and end. '
                          'Return JSON {"description": str}.'}, *media]
        def look() -> str:
            seen = str(llm.json("creative", parts, max_tokens=900)[0].get("description", ""))
            trace["inspected"].append(seen)
            return seen

        return once(ad_id, look)

    @tool
    def submit_draft(draft_json: str) -> str:
        """Submit JSON with change_type (on_screen_text|video_edit|image|caption|new_still_image), observed
        [{where, what}], peer_detail, proposed_change, short_change, cut_window_ms (or null), why, and claims
        [{text, source_id}] using source IDs from case_records."""
        if "write_todos" not in trace["tools"]:
            return "Not accepted: call write_todos with your plan first."
        if len(trace["rejections"]) >= MAX_SUBMISSIONS:
            return "No submissions left. Stop."
        try:
            draft = json.loads(draft_json)
            failed = advisor.validate(store, case, lead, peer, draft, constraints)
            if not failed and advisor._emoji_only(draft, store.ads[lead.ad_id]["ad_copy"] or ""):
                failed = ["only adds an emoji, which is not a meaningful test"]
            if not failed:
                failed = [f"not confirmed in the creative: {c}" for c in
                          advisor.unseen(llm, store, lead, draft, constraints.get("crop_top_pct"))
                          if not advisor._in_caption(c, store.ads[lead.ad_id]["ad_copy"] or "")]
            if not failed:
                missing, clash = advisor.premise(llm, store, lead, draft["proposed_change"],
                                                 constraints.get("crop_top_pct"))
                if missing or (clash and advisor._ADDS.search(draft["proposed_change"])):
                    failed = [f"the media does not support this: {missing or clash}"]
            if not failed:
                repeated = restates(draft["proposed_change"], trace)
                if repeated:
                    failed = [f"restates text already on screen: '{repeated}'; say something the creative does not"]
        except (ValueError, KeyError, TypeError, AttributeError) as err:
            failed = [f"unreadable draft: {type(err).__name__}"]
        trace["candidates"].append({"draft": draft_json[:2500], "rejected_for": failed})
        if failed:
            trace["rejections"].append("; ".join(failed))
            return "Rejected: " + "; ".join(failed)
        accepted.append(draft)
        return "Accepted. Stop now."

    saved = config.CACHE_DIR / "agentic"
    saved.mkdir(parents=True, exist_ok=True)
    saved /= hashlib.sha256(f"{MODEL}|{MAIN}|{lead.ad_id}|{peer}|{records}".encode()).hexdigest() + ".json"
    if saved.exists():
        kept = json.loads(saved.read_text(encoding="utf-8"))
        return kept["idea"], {**kept["trace"], "cached": True}
    if not llm.enabled:
        return None, {"error": "model calls disabled"}

    model = ChatGoogleGenerativeAI(model=MODEL, google_api_key=key_value(key_name) or key_value("LLM_API_KEY"), temperature=0,
                                   max_output_tokens=1500, max_retries=2, timeout=90, callbacks=[meter])
    helpers = [
        {"name": "evidence-analyst", "description": "Reads the records and says what they do and do not show, "
         "including conflicts between notes.", "system_prompt": "Report only what the records show. Be brief.",
         "tools": [case_records, explore_evidence], "model": model},
        {"name": "creative-intelligence", "description": "Inspects the delivered ads and reports what is in them.",
         "system_prompt": "Report only what inspect_creative returns. Be brief.", "tools": [inspect_creative],
         "model": model},
    ]
    agent = create_deep_agent(model=model, tools=[case_records, explore_evidence, inspect_creative, submit_draft],
                              middleware=[TodoListMiddleware()],
                              system_prompt=MAIN + "\n" + advisor._RULES, subagents=helpers)
    try:
        result = agent.invoke({"messages": [("user", "Work the case.")]},
                              {"recursion_limit": RECURSION_LIMIT, "callbacks": [meter]})
        trace["delegations"] = [c["args"].get("subagent_type") for m in result["messages"]
                                for c in getattr(m, "tool_calls", []) or [] if c["name"] == "task"]
    except Exception as err:  # bounded: whatever was accepted stands, otherwise the advisor runs
        trace["error"] = f"{type(err).__name__}: {str(err)[:200]}"
    idea = advisor._idea(store, case, lead, accepted[0], MODEL) if accepted else None
    if trace["model_calls"]:  # a bounded run is replayed as it ran, including where a limit stopped it
        saved.write_text(json.dumps({"idea": idea, "trace": trace}, ensure_ascii=False), encoding="utf-8")
    return idea, trace


def restates(change: str, agent: dict) -> str | None:
    """On-screen text, as the agent's own inspection quoted it, that the proposed new wording mostly repeats."""
    shown = guard._QUOTED.findall(" ".join((agent or {}).get("inspected", [])))
    for new in guard._QUOTED.findall(change):
        words = {w for w in guard._words(new) if w not in screen._FILLER}
        for text in shown:
            there = {w for w in guard._words(text) if w not in screen._FILLER}
            if len(words) > 1 and len(there) <= 12 and len(words & there) * 2 >= len(words):
                return text
    return None


def advise(store: Store, llm: LLM, case: Case, lead: Pair, peer: str | None, constraints: dict) -> tuple:
    """Same shape as advisor.advise: route, draft, and hand a failed or trivial draft to the agent when warranted."""
    decisions = Decisions(enabled=llm.enabled)
    routing = route(decisions, case)
    idea, record = advisor.advise(store, llm, case, lead, peer, constraints)
    state = "none" if idea is None else "weak" if record.get("kept_weak_draft") else "clean"
    agent, selected = None, "advisor"
    if state != "clean" and routing["route"] == "deep_agent":
        try:
            drafted, agent = deep(store, llm, case, lead, peer, constraints, decisions)
        except (ImportError, RuntimeError, LLMUnavailable, BudgetExceeded, ValueError) as err:
            drafted, agent = None, {"error": f"{type(err).__name__}: {str(err)[:200]}"}
        repeated = drafted and restates(drafted["proposed_change"], agent)
        if repeated:
            agent = {**agent, "not_selected": f"restates text already on screen: {repeated}"}
        elif drafted:  # it passed the screen and media checks and is not trivial
            idea, selected = drafted, "deep_agent"
    return idea, {**record, "routing": routing, "agent": agent,
                  "selection": {"advisor_draft": state, "selected": selected if idea else "none"}}
