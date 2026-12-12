from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from satyrn_fence.pi_config import render_pi_models, write_pi_models


class PiConfigTests(unittest.TestCase):
    def test_local_provider_has_pinned_model_and_sampling(self) -> None:
        config = render_pi_models(9931)
        provider = config["providers"]["satyrn-local"]
        self.assertEqual(provider["baseUrl"], "http://127.0.0.1:9931/v1")
        self.assertEqual(provider["api"], "openai-completions")
        self.assertEqual(provider["apiKey"], "local-not-a-secret")
        model = provider["models"][0]
        self.assertEqual(model["id"], "qwen3.8-27b")
        self.assertFalse(model["reasoning"])
        self.assertEqual(model["input"], ["text"])
        self.assertEqual(model["contextWindow"], 32768)
        self.assertEqual(model["maxTokens"], 4096)
        self.assertEqual(model["samplingParams"], {"temperature": 0, "top_p": 1})

    def test_config_has_no_openrouter_or_credential_interpolation(self) -> None:
        serialized = json.dumps(render_pi_models(9931)).lower()
        self.assertNotIn("openrouter", serialized)
        self.assertNotIn("${", serialized)

    def test_write_models_uses_selected_port(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "agent/models.json"
            write_pi_models(destination, 12345)
            loaded = json.loads(destination.read_text())
        self.assertEqual(
            loaded["providers"]["satyrn-local"]["baseUrl"],
            "http://127.0.0.1:12345/v1",
        )


if __name__ == "__main__":
    unittest.main()
