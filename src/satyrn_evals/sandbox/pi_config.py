"""Render a per-trial Pi provider with no hosted credentials."""

from __future__ import annotations

import json
from pathlib import Path

from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.fields import require_object, require_string
from satyrn_evals.sandbox.pinned import ModelPin, model_pin

TEMPLATE_PATH: Path = Path(__file__).resolve().parents[1] / "pi-models.template.json"
LOCAL_PROVIDER: str = "satyrn-local"
PORT_PLACEHOLDER: str = "__PORT__"
MAX_PORT: int = 65535


def pi_model_id() -> str:
    """Return the provider-prefixed model id that Pi is asked to run.

    Pi addresses a model as `provider/model`, and the local provider serves
    the pinned model id. A case that names another string makes every trial
    an agent fault, so the pin is the one owner of this value.
    """
    return f"{LOCAL_PROVIDER}/{model_pin().id}"


def _served_model(local: dict[str, JsonValue], pin: ModelPin) -> dict[str, JsonValue]:
    """Return the served model, and refuse a value that drifts from the pin.

    The template is a static resource that the package ships. It must serve
    exactly the pinned model, or Pi would name a model that the public record
    does not name and that the server does not serve.
    """
    models = local.get("models")
    if not isinstance(models, list) or not models:
        raise ValueError(f"providers.{LOCAL_PROVIDER}.models must hold one model")
    model = require_object(models[0], f"providers.{LOCAL_PROVIDER}.models[0]")
    for key, expected in (
        ("id", pin.id),
        ("contextWindow", pin.context_window),
        ("maxTokens", pin.max_output_tokens),
    ):
        actual = model.get(key)
        if actual != expected:
            raise ValueError(
                f"pi-models.template.json {key} must be {expected}, not {actual!r}"
            )
    sampling = require_object(
        model.get("samplingParams"), f"providers.{LOCAL_PROVIDER}.samplingParams"
    )
    for key, expected in (
        ("temperature", pin.temperature),
        ("top_p", pin.top_p),
    ):
        actual = sampling.get(key)
        if actual != expected:
            raise ValueError(
                f"pi-models.template.json samplingParams.{key} must be "
                f"{expected}, not {actual!r}"
            )
    return model


def render_pi_models(port: int) -> dict[str, JsonValue]:
    """Return the Pi model configuration with the loopback port applied."""
    if not 1 <= port <= MAX_PORT:
        raise ValueError(f"Invalid loopback port: {port}")
    models = require_object(read_json(TEMPLATE_PATH), "pi-models.template.json")
    providers = require_object(models.get("providers"), "providers")
    local = require_object(providers.get(LOCAL_PROVIDER), f"providers.{LOCAL_PROVIDER}")
    base_url = require_string(
        local.get("baseUrl"), f"providers.{LOCAL_PROVIDER}.baseUrl"
    )
    if PORT_PLACEHOLDER not in base_url:
        raise ValueError(
            f"providers.{LOCAL_PROVIDER}.baseUrl must hold a port placeholder"
        )
    _served_model(local, model_pin())
    local["baseUrl"] = base_url.replace(PORT_PLACEHOLDER, str(port))
    return models


def write_pi_models(destination: Path, port: int) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(render_pi_models(port), indent=2, sort_keys=True) + "\n"
    )
