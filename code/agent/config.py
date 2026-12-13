"""Paths, model chains, prices and limits. Secrets come from the environment or .env only."""
from __future__ import annotations

import os
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = CODE_DIR.parent
DATASET = Path(os.environ.get("DATASET_DIR", REPO_ROOT / "dataset"))
CACHE_DIR = CODE_DIR / "cache"
TRACE_DIR = CODE_DIR / "traces"

API_BASE = "https://generativelanguage.googleapis.com/v1beta"

# Fallback chains: the next model is tried when one is unavailable or out of quota.
MODEL_CHAINS = {
    # Held-out constraint wording for evaluation only.
    "heldout": ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite"],
    # Free tier: 20 requests a day per strong model, so those are kept for the checks that decide allocations.
    "gate": ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-4-hydrogen", "gemini-3.5-flash-lite",
             "gemini-3.1-flash-lite"],
    "creative": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
    # Advice that replaces a rejected draft; no lite fallback, because lite drafts are what failed.
    "advise": ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-4-hydrogen"],
    # No lite fallback for review: a weak reviewer gives unstable verdicts, so "not run" is better.
    "judge": ["gemini-4-hydrogen", "gemini-3.6-flash", "gemini-3.8-flash"],
}

# Drafting an idea needs little deliberation; capping it keeps output tokens down.
THINKING = {"creative": "low", "judge": "low", "advise": "low"}

# USD per 1M tokens (input, output incl. thinking). Paid-tier list prices read from
# https://ai.google.dev/gemini-api/docs/pricing on 2026-12-12. Flash prices double on 2027-01-01.
PRICES = {
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.6-flash": (0.75, 3.75),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-4-hydrogen": (1.50, 7.50),
}

# Hard ceiling on the list-price cost of all calls recorded in the ledger. A call is refused before it is sent
# if its worst case (estimated input plus the full output allowance) would take the total past this.
MAX_COST_USD = float(os.environ.get("MAX_COST_USD", "2.50"))
# Decision 1 routing and Deep Agent recovery (agent/agentic.py). Off: the 25-case comparison rejected both
# (evaluation/consolidated_report.md). AGENTIC=1 turns them on.
AGENTIC = os.environ.get("AGENTIC", "0") == "1"
# Gemini Decision 1 reads the clauses the compiler cannot type (agent/recovery.py). Off: on the fourth held-out set it
# completed more cases but also dismissed a binding restriction the rules had stopped (post_competition_report.md).
# SEMANTIC_RECOVERY=1 turns it on.
SEMANTIC_RECOVERY = os.environ.get("SEMANTIC_RECOVERY", "0") == "1"
# Also ask about clauses typed as context; the reading can then only add a stop. Off unless SEMANTIC_ESCALATE=1.
SEMANTIC_ESCALATE = os.environ.get("SEMANTIC_ESCALATE", "0") == "1"
# Cases processed at once; output order does not depend on it.
WORKERS = int(os.environ.get("WORKERS", "4"))
# Model calls one process may send, retries included.
MAX_CALLS = int(os.environ.get("MAX_CALLS", "600"))
# Minimum spacing between calls to the same model (free-tier requests-per-minute limits).
MIN_INTERVAL_S = float(os.environ.get("LLM_MIN_INTERVAL_S", "6"))


def api_key() -> str:
    from .quota import key_value
    key = key_value("LLM_API_KEY")
    if not key:
        raise RuntimeError("LLM_API_KEY is not set (environment or .env)")
    return key
