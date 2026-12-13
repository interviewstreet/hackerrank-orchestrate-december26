"""Tests for the Claude connection, costs and traces, using a fake client. No API calls."""

import json
import re
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import anthropic
import httpx2

from agent import briefs, claude, config, data, performance, pricing, trace
from agent.budget import SpendGuard, SpendLimitReached

SCHEMA = {"type": "object", "properties": {}, "additionalProperties": False}


def tokens(model=None, **counts):
    base = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
    return SimpleNamespace(**base | counts, **({"model": model} if model else {}))


def reply(text='{"ok": true}', stop_reason="end_turn", model=config.MODEL, iterations=None, **counts):
    usage = tokens(**counts)
    usage.iterations = iterations
    content = [SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text=text)]
    return SimpleNamespace(content=content, stop_reason=stop_reason, model=model, usage=usage)


class FakeClient:
    """Stands in for the SDK client. It returns a prepared message or raises an error."""

    def __init__(self, outcome):
        self.outcome = outcome
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    @contextmanager
    def _stream(self, **request):
        self.requests.append(request)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        yield SimpleNamespace(get_final_message=lambda: self.outcome)


class TempFolderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)


class ClaudeTest(TempFolderTest):
    def ask(self, outcome, content=("hello",), limit=5.0):
        self.calls = []
        self.client = FakeClient(outcome)
        self.guard = SpendGuard(limit, self.folder / "spend.jsonl")
        return claude.Claude(self.guard, self.client, None).ask("test", "system", content, SCHEMA, self.calls.append)

    def assert_fails(self, outcome, kind):
        with self.assertRaises(claude.ClaudeError) as caught:
            self.ask(outcome)
        self.assertEqual(caught.exception.kind, kind)
        self.assertEqual(len(self.calls), 1)

    def test_answer_tokens_and_cost_are_recorded(self):
        answer = self.ask(
            reply(input_tokens=1000, output_tokens=500, cache_creation_input_tokens=2000, cache_read_input_tokens=10000)
        )
        self.assertEqual(answer, {"ok": True})
        # By hand: 1000 x $4 + 500 x $20 + 2000 x $5 + 10000 x $0.20, per million tokens
        self.assertAlmostEqual(self.calls[0]["cost_usd"], 0.026)
        self.assertAlmostEqual(self.guard.spent_usd, 0.026)
        self.assertAlmostEqual(SpendGuard(5, self.folder / "spend.jsonl").spent_usd, 0.026)

    def test_fallback_model_is_recorded_separately(self):
        attempts = [tokens(input_tokens=1000), tokens("claude-opus-4-8", input_tokens=1000, output_tokens=100)]
        self.ask(reply(model="claude-opus-4-8", iterations=attempts))
        self.assertEqual(self.calls[0]["answered_by"], "claude-opus-4-8")
        self.assertEqual([item["model"] for item in self.calls[0]["usage"]], [config.MODEL, "claude-opus-4-8"])
        self.assertAlmostEqual(self.calls[0]["cost_usd"], 0.004 + 0.0075)

    def test_unusable_answers(self):
        self.assert_fails(reply(stop_reason="refusal"), claude.DECLINED)
        self.assert_fails(reply(text='{"ok": tr', stop_reason="max_tokens", output_tokens=100), claude.CUT_OFF)
        self.assertGreater(self.calls[0]["cost_usd"], 0)
        self.assert_fails(reply(text="sorry"), claude.BAD_ANSWER)

    def test_api_errors(self):
        request = httpx2.Request("POST", "https://example.invalid")
        response = httpx2.Response(529, request=request)
        self.assert_fails(anthropic.APIStatusError("busy", response=response, body=None), claude.API_ERROR)
        self.assertEqual(self.guard.spent_usd, 0)
        self.assert_fails(anthropic.APIConnectionError(request=request), claude.API_ERROR)
        self.assertGreater(self.guard.spent_usd, 0)  # it may have been billed

    def test_no_call_is_sent_over_the_limit(self):
        with self.assertRaises(SpendLimitReached):
            self.ask(reply(), limit=0.001)
        self.assertEqual(self.client.requests, [])

    def test_image_data_stays_out_of_the_record(self):
        image = claude.Image(b"image bytes", "image/jpeg", "media/a.mp4", 3.5)
        self.ask(reply(), ["look", image])
        sent = self.client.requests[0]["messages"][0]["content"][1]["source"]["data"]
        saved = self.calls[0]["content"][1]
        self.assertNotIn(sent, json.dumps(self.calls))
        self.assertEqual((saved["source"], saved["timestamp_s"], len(saved["sha256"])), ("media/a.mp4", 3.5, 64))

    def test_an_identical_question_is_paid_once(self):
        client, calls = FakeClient(reply(input_tokens=1000)), []
        guard = SpendGuard(5, self.folder / "spend.jsonl")
        image = claude.Image(b"one", "image/jpeg", "a.jpg")

        def ask(content, **options):
            asker = claude.Claude(guard, client, self.folder / "answers")  # a new run finds the saved answer
            return asker.ask("test", "system", content, SCHEMA, calls.append, **options)

        self.assertEqual(ask(["q", image]), ask(["q", image]))
        self.assertEqual(len(client.requests), 1)
        self.assertEqual((calls[1]["reused"], calls[1]["cost_usd"], calls[1]["first_cost_usd"]), (True, 0.0, 0.004))
        ask(["q", image], look=2)
        ask(["another q", image])
        ask(["q", claude.Image(b"two", "image/jpeg", "a.jpg")])
        self.assertEqual(len(client.requests), 4)

    def test_failed_answers_are_not_saved(self):
        for outcome in (reply(stop_reason="refusal"), reply(text="sorry")):
            with self.assertRaises(claude.ClaudeError):
                asker = claude.Claude(SpendGuard(5, self.folder / "s.jsonl"), FakeClient(outcome), self.folder / "answers")
                asker.ask("test", "system", ["q"], SCHEMA, lambda call: None)
        self.assertFalse((self.folder / "answers").exists())

    def test_only_one_file_calls_the_api(self):
        users = [
            path.name
            for path in config.CODE_DIR.rglob("*.py")
            if path.parent.name != "tests" and re.search(r"^\s*(import|from) anthropic", path.read_text(), re.MULTILINE)
        ]
        self.assertEqual(users, ["claude.py"])


class RealSdkTest(TempFolderTest):
    """Use the real SDK with a simulated network, so retries and streaming are tested too."""

    EVENTS = [
        {"type": "message_start", "message": {
            "id": "msg_1", "type": "message", "role": "assistant", "model": config.MODEL, "content": [],
            "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1000, "output_tokens": 1},
        }},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": '{"ok": true}'}},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
         "usage": {"output_tokens": 50}},
        {"type": "message_stop"},
    ]

    def ask(self, *replies):
        """Give each reply in turn: an error status, or a list of stream events."""
        self.requests, self.calls = [], []
        waiting = list(replies)

        def answer(request):
            self.requests.append(json.loads(request.content))
            item = waiting.pop(0)
            if isinstance(item, int):
                error = {"type": "error", "error": {"type": "overloaded_error", "message": "busy"}}
                return httpx2.Response(item, json=error)
            body = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in item)
            return httpx2.Response(200, headers={"content-type": "text/event-stream"}, text=body)

        http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(answer))
        client = anthropic.Anthropic(api_key="not-a-real-key", http_client=http, max_retries=1)
        self.guard = SpendGuard(5, self.folder / "spend.jsonl")
        return claude.Claude(self.guard, client, None).ask("test", "system", ["hello"], SCHEMA, self.calls.append)

    def test_temporary_error_is_retried(self):
        self.assertEqual(self.ask(529, self.EVENTS), {"ok": True})
        self.assertEqual(len(self.requests), 2)
        self.assertEqual((self.requests[1]["model"], self.requests[1]["fallbacks"]), (config.MODEL, "default"))
        self.assertAlmostEqual(self.calls[0]["cost_usd"], 0.005)  # 1000 x $4 + 50 x $20, per million

    def test_lasting_error_is_reported(self):
        with self.assertRaises(claude.ClaudeError) as caught:
            self.ask(529, 529)
        self.assertEqual(caught.exception.kind, claude.API_ERROR)
        self.assertEqual(self.guard.spent_usd, 0)

    def test_broken_answer_counts_as_spending(self):
        error = {"type": "error", "error": {"type": "overloaded_error", "message": "busy"}}
        with self.assertRaises(claude.ClaudeError):
            self.ask([*self.EVENTS[:3], error])
        self.assertGreater(self.guard.spent_usd, 0)


class PricingTest(unittest.TestCase):
    def test_unknown_model_is_never_understated(self):
        usage = pricing.Usage("claude-new", 1_000_000, 1_000_000)
        self.assertFalse(usage.price_is_known)
        for price in pricing.PRICES.values():
            self.assertGreater(usage.cost_usd, price.input + price.output)

    def test_total_input_includes_cached_tokens(self):
        self.assertEqual(pricing.Usage("m", 1, 2, 3, 4).total_input_tokens, 8)


class TraceTest(TempFolderTest):
    def read(self, case_id):
        return json.loads((self.folder / f"{case_id}.json").read_text(encoding="utf-8"))

    def test_trace_is_complete(self):
        dataset = data.Dataset(config.Paths.dataset)
        case = dataset.case("case_54")
        brief = briefs.Briefs(dataset.folder).get_brief(case.request["campaign_id"])
        log = trace.Trace("case_54", "run", self.folder)
        log.evidence(case, brief, briefs.find_conflicts(case.request, brief), performance.get_performance(case))
        self.assertEqual(self.read("case_54")["status"], trace.RUNNING)
        row = {"case_id": "case_54", "rationale": "Text with “quotes” and తెలుగు"}
        log.finish(row)

        saved = self.read("case_54")
        self.assertEqual((saved["status"], saved["final_row"]), (trace.COMPLETE, row))
        steps = {step["step"]: step for step in saved["steps"]}
        self.assertEqual(steps["get_brief"]["conflicts"][0]["topic"], "goal")
        self.assertEqual(steps["get_performance"]["results"][0]["secondary"]["status"], "confirmed")
        self.assertIn("records", steps["hidden_records"])

    def test_hidden_records_hold_no_values(self):
        dataset = data.Dataset(config.Paths.dataset)
        hidden = [record for case_id in dataset.scored for record in dataset.case(case_id).hidden]
        self.assertTrue(hidden)
        names = {name for record in hidden for name in vars(record)}
        self.assertEqual(names, {"source_id", "table", "reason", "is_peer"})

    def test_failure_is_recorded(self):
        trace.Trace("case_1", "run", self.folder).fail("Claude declined")
        self.assertEqual((self.read("case_1")["status"], self.read("case_1")["error"]), (trace.FAILED, "Claude declined"))

    def test_api_key_is_never_written(self):
        with mock.patch.object(config, "api_key", return_value="fake-secret-key"):
            with self.assertRaises(trace.SecretInTrace):
                trace.Trace("case_1", "run", self.folder).step("bad", text="has fake-secret-key inside")
        self.assertFalse((self.folder / "case_1.json").exists())


if __name__ == "__main__":
    unittest.main()
