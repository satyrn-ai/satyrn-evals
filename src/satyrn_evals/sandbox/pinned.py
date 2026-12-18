"""Read the pinned tool revisions that the package ships."""

from __future__ import annotations

from pathlib import Path

from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.contract import require_int, require_object, require_string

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


def pinned_int(block: dict[str, JsonValue], key: str) -> int:
    """Return one integer from a pinned block."""
    return require_int(block.get(key), f"SOURCE.json {key}")


def model_context_window() -> int:
    """Return the context window of the pinned model.

    The public budget names the pinned model's context, so it reads the
    value from SOURCE.json and does not keep a second copy that can drift.
    """
    return pinned_int(pinned_block("model"), "context_window")
