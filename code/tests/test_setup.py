"""Tests for settings, the spending limit and dataset checksums. No API calls."""

import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from agent import config, fingerprint
from agent.budget import SpendGuard, SpendLimitReached


class TempFolderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)


class ApiKeyTest(TempFolderTest):
    def read_key(self, content=None, environment=None):
        env_file = self.folder / ".env"
        if content is not None:
            env_file.write_text(content, encoding="utf-8")
        with (
            mock.patch.object(config, "ENV_FILE", env_file),
            mock.patch.dict(os.environ, environment or {}, clear=True),
        ):
            return config.api_key()

    def test_reads_env_file(self):
        self.assertEqual(self.read_key("# note\nANTHROPIC_API_KEY='fake'\n"), "fake")

    def test_environment_comes_first(self):
        self.assertEqual(self.read_key("ANTHROPIC_API_KEY=file", {"ANTHROPIC_API_KEY": "env"}), "env")

    def test_missing_or_empty_key(self):
        self.assertIsNone(self.read_key())
        self.assertIsNone(self.read_key("ANTHROPIC_API_KEY=\n"))


class SpendGuardTest(TempFolderTest):
    def guard(self, limit):
        return SpendGuard(limit, self.folder / "spend.jsonl")

    def test_stops_before_the_limit_is_passed(self):
        guard = self.guard(0.01)
        guard.reserve(0.006)
        guard.settle(0.006, 0.006, "test")
        with self.assertRaises(SpendLimitReached):
            guard.reserve(0.006)

    def run_beside_a_running_call(self, cost_usd):
        """Start a second call while the first holds most of the money."""
        guard = self.guard(0.01)
        guard.reserve(0.006)
        with ThreadPoolExecutor(1) as pool:
            second = pool.submit(guard.reserve, 0.006)
            with self.assertRaises(TimeoutError):
                second.result(timeout=0.1)  # it waits, and does not pass the limit
            guard.settle(0.006, cost_usd, "test")
            second.result(timeout=5)

    def test_waits_for_a_running_call(self):
        self.run_beside_a_running_call(cost_usd=0.001)
        with self.assertRaises(SpendLimitReached):
            self.run_beside_a_running_call(cost_usd=0.005)

    def test_exact_limit_is_allowed(self):
        self.guard(0.01).reserve(0.01)

    def test_unused_reservation_is_released(self):
        guard = self.guard(0.01)
        guard.reserve(0.009)
        guard.settle(0.009, 0.001, "test")
        guard.reserve(0.008)

    def test_limit_covers_earlier_runs(self):
        first = self.guard(0.01)
        first.reserve(0.008)
        first.settle(0.008, 0.008, "test")
        second = self.guard(0.01)
        self.assertAlmostEqual(second.spent_usd, 0.008)
        with self.assertRaises(SpendLimitReached):
            second.reserve(0.005)


class FingerprintTest(TempFolderTest):
    def test_finds_changed_added_and_removed_files(self):
        data = self.folder / "data"
        data.mkdir()
        for name in ("same", "edited", "removed"):
            (data / name).write_text(name, encoding="utf-8")
        saved = self.folder / "sums.json"
        self.assertEqual(fingerprint.save(data, saved), 3)
        self.assertEqual(fingerprint.changed_files(data, saved), [])

        (data / "edited").write_text("new", encoding="utf-8")
        (data / "removed").unlink()
        (data / "added").write_text("added", encoding="utf-8")
        self.assertEqual(fingerprint.changed_files(data, saved), ["added", "edited", "removed"])


if __name__ == "__main__":
    unittest.main()
