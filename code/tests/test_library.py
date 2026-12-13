"""Tests for the library of creative descriptions, using a fake Claude. No API calls."""

import json
import tempfile
import unittest
from pathlib import Path

from agent import config, creative, data, library
from agent.budget import SpendLimitReached


class FakeClaude:
    """Returns an empty description, and can run out of money after some calls."""

    def __init__(self, allowed=1000):
        self.allowed = allowed
        self.labels = []

    def ask(self, label, system, content, schema, record, max_tokens):
        if len(self.labels) >= self.allowed:
            raise SpendLimitReached("limit")
        self.labels.append(label)
        record({"label": label, "cost_usd": 0})
        return {name: [] for name in (*creative.TAG_FIELDS, "scenes")}


class LibraryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.Dataset(config.Paths.dataset)
        cls.groups = library.file_groups(cls.dataset)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = library.Library(self.dataset.folder, Path(folder.name))

    def test_every_file_is_covered_once(self):
        self.assertEqual(len(self.groups), 78)
        self.assertEqual(sorted(len(files) for files in self.groups if len(files) > 1), [3, 8])
        groups = [frozenset(library.file_hash(self.dataset.folder / file) for file in files) for files in self.groups]
        self.assertEqual(len(groups), len(set(groups)))
        for ad in self.dataset.ads.values():  # every ad finds its own description
            if files := data.media_files(ad):
                self.assertIn(frozenset(library.file_hash(self.dataset.folder / file) for file in files), groups)
        needed = {
            library.file_hash(self.dataset.folder / file)
            for ad in self.dataset.ads.values()
            for file in data.media_files(ad)
        }
        self.assertEqual(set().union(*groups), needed)

    def test_a_second_run_only_does_what_is_missing(self):
        groups = [files for files in self.groups if not files[0].endswith(".mp4")][:6]
        first = FakeClaude(allowed=4)
        problems = library.describe_all(first, self.library, groups, lambda text: None)
        self.assertEqual((len(first.labels), len(problems)), (4, 2))

        second = FakeClaude()
        self.assertEqual(library.describe_all(second, self.library, groups, lambda text: None), {})
        self.assertEqual(len(second.labels), 2)
        self.assertEqual(self.library.get(groups[0])["files"], groups[0])
        self.assertTrue(json.dumps(self.library.get(groups[-1])))


if __name__ == "__main__":
    unittest.main()
