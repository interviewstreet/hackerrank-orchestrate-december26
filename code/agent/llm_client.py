import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

import config
from agent.usage_tracker import UsageTracker


class ScopeRef(BaseModel):
    scope_id: str


class AllocationItem(BaseModel):
    ad_variant_id: str
    scope: ScopeRef
    allocation_usd: float


class CreativeRecItem(BaseModel):
    ad_variant_id: Optional[str] = None
    element: str
    proposed_change: str
    reference: Optional[str] = None
    source_id: Optional[str] = None
    reason: Optional[str] = None


class ComparisonItem(BaseModel):
    status: str
    comparison_id: Optional[str] = None
    arms: List[str] = Field(default_factory=list)
    varied: List[str] = Field(default_factory=list)
    held_fixed: List[str] = Field(default_factory=list)
    finding: Optional[str] = None
    decision_rule: Optional[str] = None
    estimated_cost_usd: Optional[float] = None
    available_for_test_usd: Optional[float] = None
    fits_budget: Optional[bool] = None
    fits_deadline: Optional[bool] = None


class EvidenceRefItem(BaseModel):
    source_id: str
    detail: str


class AgentDecisionOutput(BaseModel):
    allocations: List[AllocationItem] = Field(default_factory=list)
    unallocated_budget_usd: float
    creative_recommendations: List[CreativeRecItem] = Field(default_factory=list)
    comparisons: List[ComparisonItem] = Field(default_factory=list)
    uncertainties: List[str] = Field(default_factory=list)
    evidence_refs: List[EvidenceRefItem] = Field(default_factory=list)
    rationale: str


class GeminiLLMClient:
    """Multi-turn Google Gen AI SDK client with real function calling, structured JSON, cache, and explicit fallback."""

    PROMPT_VERSION = "v2_agentic"

    def __init__(
        self,
        api_key: str = config.GEMINI_API_KEY,
        model: str = config.GEMINI_MODEL,
        fallback_model: str = config.GEMINI_FALLBACK_MODEL,
        timeout_seconds: float = config.LLM_TIMEOUT_SECONDS,
        max_retries: int = config.LLM_MAX_RETRIES,
        cache_file: Path = config.LLM_CACHE_FILE,
        usage_tracker: Optional[UsageTracker] = None,
    ):
        self.api_key = api_key
        self.model = model
        self.fallback_model = fallback_model
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.cache_file = cache_file
        self.usage_tracker = usage_tracker
        self._prompt_template = (
            Path(__file__).resolve().parent / "prompts" / "campaign_reasoning.txt"
        ).read_text(encoding="utf-8")
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._cache_lock = threading.Lock()
        self._load_cache()
        self._client = None

    def _get_client(self):
        if self._client is None:
            from google import genai
            from google.genai import types

            self._client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(timeout=int(self.timeout_seconds * 1000)),
            )
        return self._client

    def _load_cache(self) -> None:
        if not self.cache_file.exists():
            return
        for line in self.cache_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
                self._cache[rec["key"]] = rec["payload"]
            except Exception:
                continue

    def _save_cache_entry(self, key: str, payload: Dict[str, Any]) -> None:
        with self._cache_lock:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cache_file, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps({"key": key, "payload": payload}, ensure_ascii=False) + "\n")

    def _make_cache_key(self, request_summary: Dict[str, Any]) -> str:
        payload = json.dumps(
            {"model": self.model, "prompt_version": self.PROMPT_VERSION, "req": request_summary},
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _call_with_retry(self, model_name: str, contents: Any, gen_config: Any) -> Tuple[Any, str]:
        client = self._get_client()
        last_err = None
        if err_str := "":
            pass
        # Fast failover on primary 503/504 after 1 retry
        effective_retries = 2 if model_name == self.model else self.max_retries
        for attempt in range(effective_retries):
            try:
                resp = client.models.generate_content(
                    model=model_name, contents=contents, config=gen_config
                )
                um = getattr(resp, "usage_metadata", None)
                in_tok = int(getattr(um, "prompt_token_count", 0) or 0)
                out_tok = int(getattr(um, "candidates_token_count", 0) or 0)
                if self.usage_tracker:
                    self.usage_tracker.record_llm_call(model_name, in_tok, out_tok, success=True)
                return resp, model_name
            except Exception as exc:
                last_err = exc
                if self.usage_tracker:
                    self.usage_tracker.record_llm_call(model_name, 0, 0, success=False)
                if attempt + 1 < self.max_retries:
                    if self.usage_tracker:
                        self.usage_tracker.record_retry()
                    err_str = str(exc).lower()
                    delay = (2 ** attempt) * (2.0 if ("429" in err_str or "503" in err_str or "504" in err_str) else 1.0)
                    time.sleep(min(delay, 8.0))
        raise last_err

    def _call_with_model_fallback(
        self, contents: Any, gen_config: Any, active_model: Optional[str] = None
    ) -> Tuple[Any, str]:
        target = active_model or self.model
        try:
            return self._call_with_retry(target, contents, gen_config)
        except Exception as primary_exc:
            if target == self.model and self.fallback_model and self.fallback_model != self.model:
                err_str = str(primary_exc).lower()
                if any(code in err_s for code in ("503", "504", "429", "unavailable", "deadline") for err_s in [err_str]):
                    return self._call_with_retry(self.fallback_model, contents, gen_config)
            raise primary_exc

    def run_agent_loop(
        self,
        request_summary: Dict[str, Any],
        callable_map: Dict[str, Callable],
        validator_fn: Optional[Callable[[Dict[str, Any]], List[str]]] = None,
        max_tool_turns: int = 8,
    ) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], str, str]:
        """
        Execute multi-turn Gemini function-calling loop, then structured JSON decision + optional 1-turn constraint correction.
        Returns (decision_dict_or_None, trajectory, status_tag, model_used).
        """
        if not self.api_key:
            return None, [], "no_api_key", "none"

        cache_key = self._make_cache_key(request_summary)
        if cache_key in self._cache:
            if self.usage_tracker:
                self.usage_tracker.record_cache_hit()
            c = self._cache[cache_key]
            return c["decision"], c["trajectory"], "cache_hit", c["model_used"]

        from google.genai import types

        tool_fns = list(callable_map.values())
        tool_config = types.GenerateContentConfig(
            tools=tool_fns,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            temperature=0.1,
        )

        initial_prompt = (
            self._prompt_template
            + "\n\nCLIENT REQUEST (JSON):\n"
            + json.dumps(request_summary, ensure_ascii=False, separators=(",", ":"))
            + "\n\nStart by calling the tools needed to investigate this request."
        )

        contents: List[Any] = [types.Content(role="user", parts=[types.Part.from_text(text=initial_prompt)])]
        trajectory: List[Dict[str, Any]] = []
        model_used = self.model

        try:
            for turn in range(1, max_tool_turns + 1):
                resp, model_used = self._call_with_model_fallback(contents, tool_config, active_model=model_used)
                fcs = getattr(resp, "function_calls", None) or []
                if not fcs:
                    if resp.candidates:
                        contents.append(resp.candidates[0].content)
                    break

                contents.append(resp.candidates[0].content)
                fn_response_parts = []
                for fc in fcs:
                    fn_name = fc.name
                    fn_args = dict(fc.args or {})
                    if self.usage_tracker:
                        self.usage_tracker.record_tool_call()
                    fn = callable_map.get(fn_name)
                    if fn is None:
                        res_str = json.dumps({"error": f"Unknown tool {fn_name}"})
                    else:
                        try:
                            res_str = fn(**fn_args)
                        except Exception as tex:
                            res_str = json.dumps({"error": f"{type(tex).__name__}: {tex}"})
                    trajectory.append({
                        "turn": turn,
                        "tool": fn_name,
                        "args": fn_args,
                        "result_preview": res_str[:240],
                    })
                    fn_response_parts.append(
                        types.Part.from_function_response(name=fn_name, response={"result": res_str})
                    )
                contents.append(types.Content(role="user", parts=fn_response_parts))

            # Final structured JSON decision turn
            contents.append(types.Content(
                role="user",
                parts=[types.Part.from_text(
                    text="Now output the final decision strictly matching the AgentDecisionOutput JSON schema."
                )],
            ))
            json_cfg = types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=AgentDecisionOutput,
            )
            final_resp, model_used = self._call_with_model_fallback(contents, json_cfg, active_model=model_used)
            decision = json.loads(final_resp.text)

            # Hard-constraint validation & 1-turn correction opportunity
            if validator_fn is not None:
                errs = validator_fn(decision)
                if errs:
                    trajectory.append({"turn": "validation_reject", "errors": errs})
                    contents.append(types.Content(role="model", parts=[types.Part.from_text(text=final_resp.text)]))
                    contents.append(types.Content(
                        role="user",
                        parts=[types.Part.from_text(
                            text="Your decision violated hard constraints: "
                            + "; ".join(errs)
                            + ". Fix these violations and return valid AgentDecisionOutput JSON."
                        )],
                    ))
                    corr_resp, model_used = self._call_with_model_fallback(contents, json_cfg, active_model=model_used)
                    decision = json.loads(corr_resp.text)
                    errs2 = validator_fn(decision)
                    if errs2:
                        trajectory.append({"turn": "correction_failed", "errors": errs2})
                        return None, trajectory, f"constraint_fallback:{';'.join(errs2[:2])}", model_used

            self._cache[cache_key] = {"decision": decision, "trajectory": trajectory, "model_used": model_used}
            self._save_cache_entry(cache_key, self._cache[cache_key])
            return decision, trajectory, "llm_ok", model_used

        except Exception as exc:
            return None, trajectory, f"llm_error:{type(exc).__name__}", model_used
