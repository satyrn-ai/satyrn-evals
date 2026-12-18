"""Typed access to the JSON values that the tests inspect."""

from __future__ import annotations

import json
from typing import cast

from satyrn_evals.runtime.json import JsonValue


def as_object(value: JsonValue) -> dict[str, JsonValue]:
    """Return one JSON object from a value under test."""
    assert isinstance(value, dict), value
    return value


def as_array(value: JsonValue) -> list[JsonValue]:
    """Return one JSON array from a value under test."""
    assert isinstance(value, list), value
    return value


def field(value: JsonValue, key: str) -> JsonValue:
    """Return one field of a JSON object under test."""
    return as_object(value)[key]


def text(value: JsonValue) -> str:
    """Return one JSON string from a value under test."""
    assert isinstance(value, str), value
    return value


def parse_json(value: str) -> JsonValue:
    """Return one JSON value from text under test."""
    return cast("JsonValue", json.loads(value))
