"""Stops the program before API spending goes over the approved limit.

Every paid call is added to a ledger file, so the limit covers all runs together.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from . import config


class SpendLimitReached(RuntimeError):
    """The next call could take total spending over the approved limit."""


class SpendGuard:
    """Reserves the highest possible cost before a call and records the real cost after it."""

    def __init__(
        self,
        limit_usd: float = config.SPEND_LIMIT_USD,
        ledger: Path = config.SPEND_LEDGER,
    ) -> None:
        self.limit_usd = limit_usd
        self.ledger = ledger
        self._changed = threading.Condition()
        self._reserved = 0.0
        self._spent = self._read_ledger()

    def _read_ledger(self) -> float:
        if not self.ledger.is_file():
            return 0.0
        with self.ledger.open(encoding="utf-8") as lines:
            return sum(json.loads(line)["cost_usd"] for line in lines if line.strip())

    @property
    def spent_usd(self) -> float:
        return self._spent

    def reserve(self, max_cost_usd: float) -> None:
        """Set money aside for a call, or raise if the limit could be passed.

        If other running calls hold the money, wait until they finish. They usually
        cost much less than they reserved.
        """
        with self._changed:
            while self._spent + self._reserved + max_cost_usd > self.limit_usd:
                if self._spent + max_cost_usd > self.limit_usd:
                    raise SpendLimitReached(
                        f"${self._spent:.2f} is spent and this call could cost up to ${max_cost_usd:.2f}, "
                        f"which would pass the ${self.limit_usd:.2f} limit."
                    )
                self._changed.wait()
            self._reserved += max_cost_usd

    def settle(self, reserved_usd: float, cost_usd: float, label: str) -> None:
        """Release the reservation and record what the call really cost."""
        entry = {
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "label": label,
            "cost_usd": cost_usd,
        }
        with self._changed:
            self._reserved -= reserved_usd
            if abs(self._reserved) < 1e-9:
                self._reserved = 0.0  # remove rounding noise
            self._spent += cost_usd
            self.ledger.parent.mkdir(parents=True, exist_ok=True)
            with self.ledger.open("a", encoding="utf-8") as out:
                out.write(json.dumps(entry) + "\n")
            self._changed.notify_all()
