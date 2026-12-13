"""Codex runtime tests: all subprocess calls are mocked."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from campaign_agent.model import DEFAULT_MODEL, JsonCache, ModelRuntime, UsageLedger


def events(*rows):
    return '\n'.join(json.dumps(row) for row in rows)


SUCCESS = events(
    {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': '{"summary":"watch"}'}},
    {'type': 'turn.completed', 'usage': {'input_tokens': 123, 'cached_input_tokens': 20, 'output_tokens': 12}},
)


class CodexRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {'CAMPAIGN_MODEL_BACKEND': 'codex', 'CAMPAIGN_CODEX': '/bin/custom-codex', 'CAMPAIGN_MODEL': 'test-model'})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.which = patch('campaign_agent.model.shutil.which', return_value='/bin/custom-codex')
        self.which.start()
        self.addCleanup(self.which.stop)
        self.ledger = UsageLedger(Path(self.temp.name) / 'usage.jsonl')
        self.runtime = ModelRuntime(JsonCache(Path(self.temp.name) / 'cache'), self.ledger, timeout=17)

    def receipts(self):
        return [json.loads(line) for line in self.ledger.path.read_text().splitlines()]

    @patch('campaign_agent.model.subprocess.run')
    def test_success_images_timeout_and_receipt(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, SUCCESS, 'secret stderr')
        result = self.runtime.run('-prompt', ['frame 1.jpg', 'frame2.jpg'])
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(json.loads(result['text']), {'summary': 'watch'})
        command = run.call_args.args[0]
        self.assertEqual(command[:5], ['/bin/custom-codex', 'exec', '--json', '--sandbox', 'read-only'])
        self.assertEqual(command.count('--image'), 2)
        self.assertIn(str(Path('frame 1.jpg').resolve()), command)
        self.assertEqual(run.call_args.kwargs['timeout'], 17)
        self.assertEqual(run.call_args.kwargs['cwd'], str(Path.cwd()))
        self.assertNotEqual(run.call_args.kwargs['cwd'], str(self.runtime.cache.root))
        self.assertFalse(run.call_args.kwargs.get('shell', False))
        self.assertEqual(len(self.receipts()), 1)
        receipt = self.receipts()[0]
        self.assertEqual((receipt['provider'], receipt['model'], receipt['input_tokens']), ('openai', 'test-model', 123))
        self.assertIsNone(receipt['cost_usd'])
        self.assertNotIn('secret', self.ledger.path.read_text())

    def test_event_parsing_uses_final_completed_assistant(self):
        raw = 'not json\n[]\n' + events(
            {'type': 'item.completed', 'item': {'type': 'reasoning', 'text': 'private'}},
            {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'earlier'}},
            {'type': 'item.updated', 'item': {'type': 'agent_message', 'text': 'partial'}},
        ) + '\n' + SUCCESS
        result = self.runtime._parse_codex_events(raw)
        self.assertEqual(result['text'], '{"summary":"watch"}')
        self.assertEqual(result['usage'][0]['cache_read_tokens'], 20)

    @patch('campaign_agent.model.subprocess.run')
    def test_cache_hit_preserves_backend_and_model(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, SUCCESS, '')
        first = self.runtime.run('same')
        second = self.runtime.run('same')
        self.assertEqual(second, {**first, 'cached': True})
        self.assertEqual(second['backend'], 'codex')
        self.assertEqual(second['model'], 'test-model')
        self.assertEqual(run.call_count, 1)
        self.assertEqual([r['kind'] for r in self.receipts()], ['model_call', 'cache_hit'])
        self.runtime.backend = 'opencode'
        self.runtime.run('same')
        self.assertEqual(run.call_count, 2)

    @patch('campaign_agent.model.subprocess.run')
    def test_unavailable(self, run):
        self.runtime.executable = None
        result = self.runtime.run('test')
        self.assertEqual(result['status'], 'unavailable')
        self.assertIn('executable not found', result['error'])
        run.assert_not_called()
        self.assertEqual(len(self.receipts()), 1)
        self.assertEqual(self.receipts()[0]['status'], 'unavailable')

    @patch('campaign_agent.model.subprocess.run')
    def test_errors_are_not_cached_or_leaked(self, run):
        for code, raw in [(1, SUCCESS), (0, SUCCESS + '\n' + events({'type': 'error', 'message': 'credential-secret'})), (0, events({'type': 'turn.failed', 'error': {'message': 'credential-secret'}})), (0, '')]:
            with self.subTest(code=code, raw=raw):
                run.return_value = subprocess.CompletedProcess([], code, raw, 'api_key=credential-secret')
                result = self.runtime.run('error')
                self.assertEqual(result['status'], 'error')
                self.assertNotIn('credential-secret', json.dumps(result))
        self.assertEqual(run.call_count, 4)
        self.assertEqual(len(self.receipts()), 4)

    @patch('campaign_agent.model.subprocess.run')
    def test_timeout_and_missing_executable_race(self, run):
        for exc, status in [(subprocess.TimeoutExpired('secret', 17), 'error'), (FileNotFoundError('secret'), 'unavailable')]:
            run.side_effect = exc
            result = self.runtime.run('test')
            self.assertEqual(result['status'], status)
            self.assertNotIn('secret', json.dumps(result))
        self.assertEqual(len(self.receipts()), 2)

    def test_codex_default_model(self):
        with patch.dict(os.environ, {'CAMPAIGN_MODEL_BACKEND': 'codex'}, clear=True):
            runtime = ModelRuntime(self.runtime.cache, self.ledger)
        self.assertEqual(runtime.model, 'gpt-6-astra')

    @patch('campaign_agent.model.subprocess.run')
    def test_failure_includes_sanitized_stderr(self, run):
        stderr = ('\x1b[31mError: model unavailable\x1b[0m\n'
                  'Authorization: Bearer hidden-bearer '
                  'api_key="quoted secret" password=hidden-password '
                  'sk-hidden-key https://user:pass@example.com/?token=hidden '
                  'environment-secret')
        run.return_value = subprocess.CompletedProcess([], 1, '', stderr)
        with patch.dict(os.environ, {'TEST_API_KEY': 'environment-secret'}):
            result = self.runtime.run('test')
        self.assertIn('codex exited with code 1: Error: model unavailable', result['error'])
        for secret in ['hidden', 'quoted secret', 'environment-secret', 'user:pass', '\x1b']:
            self.assertNotIn(secret, result['error'])
        self.assertNotIn('model unavailable', self.ledger.path.read_text())
        self.assertLessEqual(len(self.runtime._sanitize_codex_stderr('x' * 1000)), 400)
        self.assertNotIn('secret', self.runtime._sanitize_codex_stderr('token=' + 'secret' * 200))

    def test_opencode_is_default(self):
        with patch.dict(os.environ, {}, clear=True):
            runtime = ModelRuntime(self.runtime.cache, self.ledger)
        self.assertEqual(runtime.backend, 'opencode')
        self.assertEqual(runtime.model, DEFAULT_MODEL)


if __name__ == '__main__':
    unittest.main()
