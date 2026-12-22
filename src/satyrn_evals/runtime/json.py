"""The one alias for untyped JSON data, and the one function that reads it."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from pathlib import Path

type JsonValue = (
    bool | int | float | str | list["JsonValue"] | dict[str, "JsonValue"] | None
)


def read_json(path: Path) -> JsonValue:
    """Read one JSON file without a schema. A model owns the data after this call."""
    # json.loads returns Any. This cast is the one place where untyped data
    # enters the package, and this comment is the exception that rule 2 allows.
    return cast("JsonValue", json.loads(path.read_text()))
