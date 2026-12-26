"""Render a per-trial Pi provider with no hosted credentials."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.fields import require_object, require_string

if TYPE_CHECKING:
    from satyrn_evals.sandbox.model_profile import ModelSettings

TEMPLATE_PATH: Path = Path(__file__).resolve().parents[1] / "pi-models.template.json"
LOCAL_PROVIDER: str = "satyrn-local"
PORT_PLACEHOLDER: str = "__PORT__"
MAX_PORT: int = 65535


def pi_model_id(model: ModelSettings) -> str:
    """Return the provider-prefixed model id that Pi is asked to run.

    Pi addresses a model as `provider/model`, and the local provider serves
    the selected model id. The selected model profile is the one owner of
    this value.
    """
    return f"{LOCAL_PROVIDER}/{model.id}"


def _served_model(
    local: dict[str, JsonValue], settings: ModelSettings
) -> dict[str, JsonValue]:
    """Return the served model block for the selected settings."""
    models = local.get("models")
    if not isinstance(models, list) or not models:
        raise ValueError(f"providers.{LOCAL_PROVIDER}.models must hold one model")
    model = require_object(models[0], f"providers.{LOCAL_PROVIDER}.models[0]")
    sampling = require_object(
        model.get("samplingParams"), f"providers.{LOCAL_PROVIDER}.samplingParams"
    )
    model.update(
        {
            "id": settings.id,
            "name": settings.id,
            "contextWindow": settings.context_window,
            "maxTokens": settings.max_output_tokens,
        }
    )
    sampling.update(
        {
            "temperature": settings.temperature,
            "top_p": settings.top_p,
        }
    )
    return model


def render_pi_models(port: int, model: ModelSettings) -> dict[str, JsonValue]:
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
    _served_model(local, model)
    local["baseUrl"] = base_url.replace(PORT_PLACEHOLDER, str(port))
    return models


def write_pi_models(destination: Path, port: int, model: ModelSettings) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(render_pi_models(port, model), indent=2, sort_keys=True) + "\n"
    )
