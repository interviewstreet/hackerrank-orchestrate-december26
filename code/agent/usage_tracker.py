from collections import defaultdict
from typing import Dict


# Gemini Flash pricing rates (USD per 1M tokens)
MODEL_PRICING_PER_1M = {
    "gemini-3.5-flash": (0.15, 0.60),
    "gemini-3.5-flash-lite": (0.075, 0.30),
    "gemini-3.8-flash": (0.15, 0.60),
}


class UsageTracker:
    """Tracks actual LLM API calls, tool calls, retries, token usage, cache hits, fallbacks, and cost."""

    def __init__(self, provider: str = "google-gemini", model: str = "gemini-3.5-flash"):
        self.provider = provider
        self.model = model
        self.requests_processed = 0
        self.model_calls = 0
        self.successful_calls = 0
        self.failed_calls = 0
        self.tool_calls = 0
        self.retries = 0
        self.cache_hits = 0
        self.fallback_count = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.estimated_cost_usd = 0.0
        self.per_model: Dict[str, Dict] = defaultdict(lambda: {
            "calls": 0, "success": 0, "failed": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0
        })

    def record_llm_call(self, model_name: str, in_tokens: int, out_tokens: int, success: bool = True) -> None:
        self.model_calls += 1
        pm = self.per_model[model_name]
        pm["calls"] += 1
        if success:
            self.successful_calls += 1
            pm["success"] += 1
            self.input_tokens += in_tokens
            self.output_tokens += out_tokens
            pm["input_tokens"] += in_tokens
            pm["output_tokens"] += out_tokens
            in_rate, out_rate = MODEL_PRICING_PER_1M.get(model_name, (0.15, 0.60))
            cost = (in_tokens / 1_000_000.0) * in_rate + (out_tokens / 1_000_000.0) * out_rate
            self.estimated_cost_usd += cost
            pm["cost_usd"] += cost
        else:
            self.failed_calls += 1
            pm["failed"] += 1

    def record_tool_call(self) -> None:
        self.tool_calls += 1

    def record_retry(self) -> None:
        self.retries += 1

    def record_cache_hit(self) -> None:
        self.cache_hits += 1

    def record_request_outcome(self, used_llm: bool) -> None:
        self.requests_processed += 1
        if not used_llm:
            self.fallback_count += 1

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def to_dict(self) -> Dict:
        n = max(1, self.requests_processed)
        used_any_llm = self.successful_calls > 0 or self.cache_hits > 0
        return {
            "provider": self.provider if used_any_llm else "deterministic-local",
            "model": self.model if used_any_llm else "evidence-engine-v1",
            "requests_processed": self.requests_processed,
            "model_calls": self.model_calls,
            "successful_calls": self.successful_calls,
            "failed_calls": self.failed_calls,
            "tool_calls": self.tool_calls,
            "retries": self.retries,
            "cache_hits": self.cache_hits,
            "fallback_count": self.fallback_count,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "avg_tokens_per_request": round(self.total_tokens / n, 2),
            "estimated_cost_usd": round(self.estimated_cost_usd, 6),
            "estimated_cost_per_request_usd": round(self.estimated_cost_usd / n, 6),
            "per_model": dict(self.per_model),
        }
