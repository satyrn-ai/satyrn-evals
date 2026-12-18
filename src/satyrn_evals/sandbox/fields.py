"""Validate one field of untyped JSON data before a model owns it.

These guards sit below the host profile and the pinned source, so both can
name a field and refuse a value of another type without a cycle.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from satyrn_evals.runtime.json import JsonValue


def require_int(value: JsonValue, field: str) -> int:
    """Return one JSON integer, or raise when the field holds another type."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise ValueError(f"{field} must be an integer")


def require_float(value: JsonValue, field: str) -> float:
    """Return one JSON number as a float, or raise for another type."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    raise ValueError(f"{field} must be a number")


def require_object(value: JsonValue, field: str) -> dict[str, JsonValue]:
    """Return one JSON object, or raise when the field holds another type."""
    if isinstance(value, dict):
        return value
    raise ValueError(f"{field} must be an object")


def require_string(value: JsonValue, field: str) -> str:
    """Return one non-empty JSON string, or raise for another type."""
    if isinstance(value, str) and value:
        return value
    raise ValueError(f"{field} must be a non-empty string")
