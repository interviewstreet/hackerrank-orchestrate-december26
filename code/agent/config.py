"""All settings in one place: paths, model, prices and the spending limit."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[1]
ROOT = CODE_DIR.parent

PROMPTS_DIR = CODE_DIR / "prompts"
CHECKSUMS_FILE = CODE_DIR / "dataset_checksums.json"
WORK_DIR = ROOT / ".work"  # local working files, never submitted
SPEND_LEDGER = WORK_DIR / "spend.jsonl"
TRACES_DIR = WORK_DIR / "traces"
RUNS_DIR = WORK_DIR / "runs"  # one folder per run, with its traces
FRAMES_DIR = WORK_DIR / "frames"
DESCRIPTIONS_DIR = WORK_DIR / "descriptions"
ANSWERS_DIR = WORK_DIR / "answers"
TRANSCRIPTS_DIR = WORK_DIR / "transcripts"
SPEECH_MODEL = WORK_DIR / "models" / "ggml-large-v3-turbo.bin"
ENV_FILE = ROOT / ".env"
KEY_NAME = "ANTHROPIC_API_KEY"

MODEL = "claude-opus-5-5"
EFFORT = "medium"  # how much Claude thinks before it answers
API_RETRIES = 5  # for temporary errors, with a growing pause between tries

# Total spending allowed across all runs. Raise it only with the owner's approval.
SPEND_LIMIT_USD = 90.00


@dataclass(frozen=True)
class Paths:
    """Input folder and output file for one run."""

    dataset: Path = ROOT / "dataset"
    output: Path = ROOT / "output.csv"


def api_key() -> str | None:
    """Return the API key from the environment or .env. Never print the result."""
    value = os.environ.get(KEY_NAME, "").strip()
    if value:
        return value
    if not ENV_FILE.is_file():
        return None
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        name, separator, raw = line.strip().removeprefix("export ").partition("=")
        if separator and name.strip() == KEY_NAME:
            return raw.strip().strip("'\"") or None
    return None
