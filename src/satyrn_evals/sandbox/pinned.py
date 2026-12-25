"""Read the pinned tool revisions that the package ships."""

from __future__ import annotations

from pathlib import Path

from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.fields import require_object, require_string

SOURCE_PATH: Path = Path(__file__).resolve().parents[1] / "SOURCE.json"


def pinned_block(name: str) -> dict[str, JsonValue]:
    """Return one named block from the packaged SOURCE.json."""
    source = read_json(SOURCE_PATH)
    if isinstance(source, dict):
        return require_object(source.get(name), f"SOURCE.json {name}")
    raise ValueError(f"{SOURCE_PATH} must contain a JSON object")


def pinned_string(block: dict[str, JsonValue], key: str) -> str:
    """Return one non-empty string from a pinned block."""
    return require_string(block.get(key), f"SOURCE.json {key}")
