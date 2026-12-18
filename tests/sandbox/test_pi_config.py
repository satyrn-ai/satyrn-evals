from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from satyrn_evals.sandbox.pi_config import render_pi_models, write_pi_models
from tests.support import as_array, as_object, field, parse_json


class PiConfigTests(unittest.TestCase):
    def test_local_provider_has_pinned_model_and_sampling(self) -> None:
        config = render_pi_models(9931)
        providers = as_object(field(config, "providers"))
        provider = as_object(providers["satyrn-local"])
        self.assertEqual(field(provider, "baseUrl"), "http://127.0.0.1:9931/v1")
        self.assertEqual(field(provider, "api"), "openai-completions")
        self.assertEqual(field(provider, "apiKey"), "local-not-a-secret")
        model = as_object(as_array(field(provider, "models"))[0])
        self.assertEqual(field(model, "id"), "qwen3.8-27b")
        self.assertFalse(field(model, "reasoning"))
        self.assertEqual(field(model, "input"), ["text"])
        self.assertEqual(field(model, "contextWindow"), 32768)
        self.assertEqual(field(model, "maxTokens"), 4096)
        self.assertEqual(field(model, "samplingParams"), {"temperature": 0, "top_p": 1})

    def test_config_has_no_openrouter_or_credential_interpolation(self) -> None:
        serialized = json.dumps(render_pi_models(9931)).lower()
        self.assertNotIn("openrouter", serialized)
        self.assertNotIn("${", serialized)

    def test_write_models_uses_selected_port(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "agent/models.json"
            write_pi_models(destination, 12345)
            loaded = parse_json(destination.read_text())
        provider = as_object(as_object(field(loaded, "providers"))["satyrn-local"])
        self.assertEqual(field(provider, "baseUrl"), "http://127.0.0.1:12345/v1")


if __name__ == "__main__":
    unittest.main()
