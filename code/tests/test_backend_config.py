import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

CODE_ROOT = Path(__file__).resolve().parents[1]
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from main import CampaignAPI, build_parser  # noqa: E402
from campaign_agent.model import DEFAULT_CODEX_MODEL, DEFAULT_MODEL, JsonCache, ModelRuntime, UsageLedger  # noqa: E402
from campaign_agent.report import _timestamp  # noqa: E402


class BackendConfigTests(unittest.TestCase):
    def test_cli_leaves_model_selection_to_selected_backend(self):
        with patch.dict(os.environ, {}, clear=True):
            args = build_parser().parse_args([])
        self.assertIsNone(args.model)

    def test_backend_selects_its_own_default_model(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.dict(os.environ, {}, clear=True):
                opencode = ModelRuntime(JsonCache(root / "open-cache"), UsageLedger(root / "open.jsonl"))
            with patch.dict(os.environ, {"CAMPAIGN_MODEL_BACKEND": "codex"}, clear=True):
                codex = ModelRuntime(JsonCache(root / "codex-cache"), UsageLedger(root / "codex.jsonl"))
            self.assertEqual(opencode.model, DEFAULT_MODEL)
            self.assertEqual(codex.model, DEFAULT_CODEX_MODEL)
            self.assertEqual(codex.backend, "codex")

    def test_environment_model_overrides_backend_default(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(
            os.environ,
            {"CAMPAIGN_MODEL_BACKEND": "codex", "CAMPAIGN_MODEL": "gpt-6-astra-custom"},
            clear=True,
        ):
            runtime = ModelRuntime(JsonCache(Path(temp) / "cache"), UsageLedger(Path(temp) / "usage.jsonl"))
        self.assertEqual(runtime.model, "gpt-6-astra-custom")

    def test_reused_in_process_media_has_a_zero_usage_model_trace(self):
        api = object.__new__(CampaignAPI)
        api.runtime = type("Runtime", (), {"backend": "codex"})()
        api.model = "gpt-6-astra"
        hit = api._memory_cache_call(
            "ad_variant", {"status": "inspected", "model": "gpt-6-astra"}
        )
        self.assertEqual(hit["cache_source"], "in_process_media_cache")
        self.assertTrue(hit["cached"])
        self.assertEqual(hit["provider"], "openai")
        self.assertEqual(hit["input_tokens"], 0)
        self.assertEqual(hit["cost_usd"], 0.0)
        self.assertIsNone(api._memory_cache_call("ad_unavailable", {"status": "unavailable"}))

    def test_creative_reference_keeps_fractional_segment_bounds(self):
        self.assertEqual(_timestamp(34610), "00:34.61")
        self.assertEqual(_timestamp(35800), "00:35.80")


if __name__ == "__main__":
    unittest.main()
