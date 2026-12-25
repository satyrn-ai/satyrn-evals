from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from satyrn_evals.sandbox.pi_config import (
    TEMPLATE_PATH,
    render_pi_models,
    write_pi_models,
)
from tests.model_profile_helpers import model_settings
from tests.support import as_array, as_object, field, parse_json


class PiConfigTests(unittest.TestCase):
    def test_local_provider_has_pinned_model_and_sampling(self) -> None:
        config = render_pi_models(9931, model_settings())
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

    def test_served_model_values_match_the_pinned_source(self) -> None:
        """The shipped template must serve exactly the pinned model block.

        The template is a static resource. A pin change that does not reach it
        would serve a model that the public record does not name.
        """
        pin = model_settings()
        providers = as_object(field(render_pi_models(9931, pin), "providers"))
        provider = as_object(providers["satyrn-local"])
        model = as_object(as_array(field(provider, "models"))[0])
        sampling = as_object(field(model, "samplingParams"))

        self.assertEqual(field(model, "id"), pin.id)
        self.assertEqual(field(model, "name"), pin.id)
        self.assertEqual(field(model, "contextWindow"), pin.context_window)
        self.assertEqual(field(model, "maxTokens"), pin.max_output_tokens)
        self.assertEqual(field(sampling, "temperature"), pin.temperature)
        self.assertEqual(field(sampling, "top_p"), pin.top_p)

    def test_the_selected_model_values_reach_the_rendered_model(self) -> None:
        """A selected model must replace the template values."""
        pin = replace(
            model_settings(),
            id="other-model",
            context_window=1234,
            max_output_tokens=64,
            temperature=0.5,
            top_p=0.25,
        )
        providers = as_object(field(render_pi_models(9931, pin), "providers"))
        provider = as_object(providers["satyrn-local"])
        model = as_object(as_array(field(provider, "models"))[0])

        self.assertEqual(field(model, "id"), "other-model")
        self.assertEqual(field(model, "name"), "other-model")
        self.assertEqual(field(model, "contextWindow"), 1234)
        self.assertEqual(field(model, "maxTokens"), 64)
        self.assertEqual(
            field(model, "samplingParams"), {"temperature": 0.5, "top_p": 0.25}
        )

    def test_a_template_without_a_model_block_is_refused(self) -> None:
        """A template that names no model must not render."""
        document = as_object(parse_json(TEMPLATE_PATH.read_text()))
        provider = as_object(as_object(field(document, "providers"))["satyrn-local"])
        provider["models"] = []

        with tempfile.TemporaryDirectory() as temporary:
            empty = Path(temporary) / "pi-models.template.json"
            empty.write_text(json.dumps(document))
            with (
                patch("satyrn_evals.sandbox.pi_config.TEMPLATE_PATH", empty),
                self.assertRaises(ValueError) as caught,
            ):
                render_pi_models(9931, model_settings())

        self.assertIn("models", str(caught.exception))

    def test_config_has_no_openrouter_or_credential_interpolation(self) -> None:
        serialized = json.dumps(render_pi_models(9931, model_settings())).lower()
        self.assertNotIn("openrouter", serialized)
        self.assertNotIn("${", serialized)

    def test_write_models_uses_selected_port(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "agent/models.json"
            write_pi_models(destination, 12345, model_settings())
            loaded = parse_json(destination.read_text())
        provider = as_object(as_object(field(loaded, "providers"))["satyrn-local"])
        self.assertEqual(field(provider, "baseUrl"), "http://127.0.0.1:12345/v1")


if __name__ == "__main__":
    unittest.main()
