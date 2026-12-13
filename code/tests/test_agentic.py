"""Decision 1 client and routing with a fake transport: no network and no quota."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import agentic, decide  # noqa: E402


def yes(p):
    return {"type": "noul", "noul": p, "confidence": max(p, 1 - p)}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class DecisionLayer(unittest.TestCase):
    def make(self, reply):
        folder = Path(tempfile.mkdtemp())
        self.sent, clock = [], Clock()

        def transport(input_blocks, questions):
            self.sent.append(questions)
            if isinstance(reply, Exception):
                raise reply
            return {"answers": {k: reply(k) for k in questions}, "usage": {"total_input_tokens": 100}}

        self.clock = clock
        return decide.Decisions(transport, folder / "cache", folder / "ledger.jsonl", clock, clock.sleep)

    def answers(self, level, confidence, ambiguity):
        return lambda k: (yes(ambiguity) if k == "ambiguous" else yes(0.5) if k.startswith("wants") else
                          {"type": "choice", "choice": level, "confidence": confidence})

    def test_decision_changes_the_route_and_is_cached(self):
        case = type("Case", (), {"request": {"question": "Propose a change."}, "spec": {}})()
        for level, confidence, ambiguity, expected in (("strategic", 0.9, 0.1, "deep_agent"),
                                                       ("direct", 0.9, 0.1, "advisor"),
                                                       ("multi_step", 0.4, 0.1, "advisor"),
                                                       ("direct", 0.9, 0.9, "deep_agent")):
            client = self.make(self.answers(level, confidence, ambiguity))
            self.assertEqual(agentic.route(client, case)["route"], expected)
            agentic.route(client, case)
            self.assertEqual(len(self.sent), 1)
        self.assertAlmostEqual(client.spent(), 100 * 0.10 / 1e6)

    def test_errors_fall_back_to_the_advisor(self):
        case = type("Case", (), {"request": {"question": "Anything."}, "spec": {}})()
        self.assertEqual(agentic.route(self.make(RuntimeError("503")), case)["route"], "advisor")

    def test_incomplete_reply_is_not_used_or_cached(self):
        client = self.make(lambda k: yes(0.9))
        client.transport = lambda i, q: {"answers": {}}
        self.assertIsNone(client.ask("x", {"a": decide.noul("?")}))
        self.assertEqual(list(client.cache.iterdir()), [])

    def test_token_rate_limit_waits_for_the_next_minute(self):
        client = self.make(lambda k: yes(0.9))
        big = "x" * 80_000  # about 40k tokens by the high estimate
        send = client.transport
        client.transport = lambda i, q: {**send(i, q), "usage": {"total_input_tokens": 40_000}}
        client.ask(big, {"a": decide.noul("?")})
        before = self.clock.now
        client.ask(big + "y", {"a": decide.noul("?")})
        self.assertGreaterEqual(self.clock.now - before, 60)


if __name__ == "__main__":
    unittest.main()
