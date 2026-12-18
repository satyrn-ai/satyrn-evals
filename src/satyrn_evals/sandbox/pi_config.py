"""Render a per-trial Pi provider with no hosted credentials."""

from __future__ import annotations

import json
from pathlib import Path

from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.contract import require_object, require_string

TEMPLATE_PATH: Path = Path(__file__).resolve().parents[1] / "pi-models.template.json"
LOCAL_PROVIDER: str = "satyrn-local"
PORT_PLACEHOLDER: str = "__PORT__"
MAX_PORT: int = 65535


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
    local["baseUrl"] = base_url.replace(PORT_PLACEHOLDER, str(port))
    return models


def write_pi_models(destination: Path, port: int) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(render_pi_models(port), indent=2, sort_keys=True) + "\n"
    )
