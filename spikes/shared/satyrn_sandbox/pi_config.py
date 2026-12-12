"""Render a per-trial Pi provider with no hosted credentials."""

from __future__ import annotations

import json
from pathlib import Path


def render_pi_models(port: int) -> dict:
    if not 1 <= port <= 65535:
        raise ValueError(f"Invalid loopback port: {port}")
    template = Path(__file__).resolve().parents[1] / "pi-models.template.json"
    rendered = template.read_text().replace("__PORT__", str(port))
    return json.loads(rendered)


def write_pi_models(destination: Path, port: int) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(render_pi_models(port), indent=2, sort_keys=True) + "\n")
