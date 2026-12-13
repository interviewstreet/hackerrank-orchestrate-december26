"""Tests for the usage report. No API calls."""

import json
import tempfile
import unittest
from pathlib import Path

from evaluation import usage


def call(label, model="model-a", cost=1.0, **more):
    tokens = {"input_tokens": 10, "cache_write_tokens": 5, "cache_read_tokens": 100, "output_tokens": 20}
    return {"label": label, "usage": [{"model": model, "cost_usd": cost, **tokens}], **more}


class UsageTest(unittest.TestCase):
    def test_input_includes_cached_tokens(self):
        item = usage.total([call("write plan case_1"), call("read case_1")])
        self.assertEqual((item.calls, item.all_input, item.output, item.tokens), (2, 230, 40, 270))
        self.assertEqual(item.cost_usd, 2.0)

    def test_a_reused_answer_counts_with_its_first_cost(self):
        self.assertEqual(usage.total([call("write plan case_1", cost_usd=0.0, reused=True)]).cost_usd, 1.0)

    def test_a_fallback_counts_for_both_models(self):
        both = call("write plan case_1")
        both["usage"] += call("x", "model-b", 2.0)["usage"]
        models = usage.by_model([both])
        self.assertEqual({name: item.cost_usd for name, item in models.items()}, {"model-a": 1.0, "model-b": 2.0})

    def test_retries_of_descriptions_are_counted(self):
        with tempfile.TemporaryDirectory() as folder:
            for run, labels in (("run-1", ["describe a"]), ("run-2", ["describe a", "describe a", "describe b"])):
                (Path(folder) / run).mkdir()
                lines = "".join(json.dumps(call(label)) + "\n" for label in labels)
                (Path(folder) / run / "preparation.jsonl").write_text(lines, encoding="utf-8")
            self.assertEqual(len(usage.read_descriptions(Path(folder))), 3)


if __name__ == "__main__":
    unittest.main()
