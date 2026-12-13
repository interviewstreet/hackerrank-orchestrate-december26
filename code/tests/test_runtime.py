"""Quota broker, client recovery, concurrency and candidate selection, with fake calls: no network."""
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent import advisor, agentic, config  # noqa: E402
from agent.llm import LLM, BudgetExceeded, LLMUnavailable  # noqa: E402
from agent.quota import Broker  # noqa: E402

MODEL = "gemini-3.5-flash-lite"


def http(code, detail=""):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(detail.encode()))


class Client(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        patches = [mock.patch.object(config, "CACHE_DIR", self.folder), mock.patch.object(config, "MIN_INTERVAL_S", 0),
                   mock.patch.object(config, "MAX_COST_USD", 1.0), mock.patch("agent.llm.time.sleep")]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def client(self, outcomes):
        broker = Broker(self.folder / "quota.json", (("one", "A"), ("two", "B")), lambda name: f"key-{name}")
        llm = LLM(cache_dir=self.folder / "llm", chains={"creative": [MODEL]}, broker=broker)
        self.calls = []

        def call(model, body, purpose, key, parse, api_key):
            self.calls.append(api_key)
            outcome = outcomes(api_key, len(self.calls))
            if isinstance(outcome, Exception):
                raise outcome
            return outcome, {"model": model}

        llm._call = call
        return llm

    def ask(self, llm, text="x"):
        return llm.json("creative", [{"text": text}])[0]

    def test_daily_quota_moves_to_the_other_project_and_is_remembered(self):
        llm = self.client(lambda key, n: http(429, "PerDay") if key == "key-A" else {"ok": 1})
        self.assertEqual(self.ask(llm), {"ok": 1})
        self.ask(llm, "y")
        self.assertEqual(self.calls, ["key-A", "key-B", "key-B"])

    def test_network_errors_and_invalid_replies_are_retried(self):
        errors = [urllib.error.URLError("down"), ValueError("not JSON"), http(503)]
        llm = self.client(lambda key, n: errors[n - 1] if n <= 3 else {"ok": n})
        self.assertEqual(self.ask(llm), {"ok": 4})

    def test_exhausted_everywhere_raises_and_nothing_is_cached(self):
        llm = self.client(lambda key, n: http(429, "PerDay"))
        with self.assertRaises(LLMUnavailable):
            self.ask(llm)
        self.assertEqual(list((self.folder / "llm").iterdir()), [])

    def test_identical_concurrent_requests_call_once_and_keys_stay_per_thread(self):
        llm = self.client(lambda key, n: {"ok": 1})
        with ThreadPoolExecutor(8) as pool:
            used = list(pool.map(lambda _: (self.ask(llm), len(llm.used_keys))[1], range(16)))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(llm.used_keys, [])
        self.assertTrue(all(n >= 1 for n in used))

    def test_reservations_in_flight_count_against_the_ceiling(self):
        llm = self.client(lambda key, n: {"ok": 1})
        llm.inflight = 1.0
        with self.assertRaises(BudgetExceeded):
            self.ask(llm)
        self.assertEqual(self.calls, [])


class Selection(unittest.TestCase):
    """The agent only ever replaces a missing or trivial advisor draft."""

    def run_route(self, advisor_result, decision_route, agent_idea):
        with mock.patch.object(agentic, "route", return_value={"route": decision_route}), \
                mock.patch.object(advisor, "advise", return_value=advisor_result), \
                mock.patch.object(agentic, "deep", return_value=(agent_idea, {})) as deep, \
                mock.patch.object(agentic, "restates", return_value=None):
            llm = type("L", (), {"enabled": False})()
            idea, record = agentic.advise(None, llm, None, None, None, {})
        return idea, record["selection"], deep.called

    def test_clean_draft_is_kept_without_calling_the_agent(self):
        idea, selection, called = self.run_route(("draft", {}), "deep_agent", {"proposed_change": "other"})
        self.assertEqual((idea, selection["selected"], called), ("draft", "advisor", False))

    def test_weak_or_missing_draft_goes_to_the_agent_when_routed(self):
        for result in (("weak", {"kept_weak_draft": True}), (None, {})):
            idea, selection, called = self.run_route(result, "deep_agent", {"proposed_change": "better"})
            self.assertEqual((idea["proposed_change"], selection["selected"], called), ("better", "deep_agent", True))

    def test_wording_that_repeats_what_is_on_screen_is_recognised(self):
        seen = {"inspected": ["On-screen text from 1s to 5s: 'Send a free gift secretly'."]}
        self.assertTrue(agentic.restates("Add the text 'Send a free bar today' at the end.", seen))
        self.assertIsNone(agentic.restates("Add the text 'Look out for a poster near you' at the end.", seen))

    def test_weak_or_missing_draft_is_replaced_only_by_new_wording(self):
        draft = {"proposed_change": "Add the text 'Send a free bar today' at the end."}
        seen = {"inspected": ["On-screen text: 'Send a free gift secretly'."]}
        with mock.patch.object(agentic, "route", return_value={"route": "deep_agent"}), \
                mock.patch.object(advisor, "advise", return_value=("weak", {"kept_weak_draft": True})), \
                mock.patch.object(agentic, "deep", return_value=(draft, seen)):
            idea, record = agentic.advise(None, type("L", (), {"enabled": False})(), None, None, None, {})
        self.assertEqual((idea, record["selection"]["selected"]), ("weak", "advisor"))

    def test_agent_failure_and_direct_route_fall_back(self):
        self.assertEqual(self.run_route(("weak", {"kept_weak_draft": True}), "deep_agent", None)[0], "weak")
        self.assertFalse(self.run_route((None, {}), "advisor", "x")[2])


if __name__ == "__main__":
    unittest.main()
