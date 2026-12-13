"""Token counts and what they cost, at Anthropic's published API prices."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from typing import Any

MOST_IMAGE_TOKENS = 4_784  # larger images are made smaller before Claude sees them


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens."""

    input: float
    output: float
    cache_read: float

    @property
    def cache_write(self) -> float:
        return self.input * 1.25  # the rate for the five-minute cache that we use


PRICES = {
    "claude-opus-5-5": Price(input=4.00, output=20.00, cache_read=0.20),
    "claude-opus-5": Price(input=5.00, output=25.00, cache_read=0.50),
    "claude-opus-4-8": Price(input=5.00, output=25.00, cache_read=0.50),
    "claude-sonnet-5-5": Price(input=2.00, output=10.00, cache_read=0.10),
}
# For a fallback model that is not listed. It is high on purpose, so costs are never understated.
UNKNOWN_MODEL = Price(input=10.00, output=50.00, cache_read=1.00)


@dataclass(frozen=True)
class Usage:
    """Tokens used by one model in one attempt."""

    model: str
    input_tokens: int
    output_tokens: int
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0

    @property
    def total_input_tokens(self) -> int:
        """`input_tokens` leaves out cached tokens, so add them back."""
        return self.input_tokens + self.cache_write_tokens + self.cache_read_tokens

    @property
    def price_is_known(self) -> bool:
        return self.model in PRICES

    @property
    def cost_usd(self) -> float:
        price = PRICES.get(self.model, UNKNOWN_MODEL)
        return (
            self.input_tokens * price.input
            + self.output_tokens * price.output
            + self.cache_write_tokens * price.cache_write
            + self.cache_read_tokens * price.cache_read
        ) / 1_000_000


def read_usage(message: Any, requested_model: str) -> list[Usage]:
    """Read token counts from a response, one entry per attempt.

    If Claude declines and another model answers, each attempt is listed separately.
    """
    attempts = message.usage.iterations or []
    if not attempts:
        return [_usage(message.usage, message.model)]
    return [_usage(item, getattr(item, "model", None) or requested_model) for item in attempts]


def _usage(source: Any, model: str) -> Usage:
    return Usage(
        model=model,
        input_tokens=source.input_tokens,
        output_tokens=source.output_tokens,
        cache_write_tokens=source.cache_creation_input_tokens or 0,
        cache_read_tokens=source.cache_read_input_tokens or 0,
    )


def image_tokens(width: int, height: int) -> int:
    """Return what an image costs: one token for each block of 28 x 28 pixels."""
    return min(ceil(width / 28) * ceil(height / 28), MOST_IMAGE_TOKENS)


def highest_cost(text_bytes: int, image_tokens: int, max_output_tokens: int) -> float:
    """Return a safe upper estimate, used to reserve money before a call."""
    input_tokens = text_bytes / 2 + image_tokens
    return (input_tokens * UNKNOWN_MODEL.cache_write + max_output_tokens * UNKNOWN_MODEL.output) / 1_000_000
