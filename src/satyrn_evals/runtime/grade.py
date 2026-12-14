"""The rules that score a workspace against the authored case layout."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Layout(BaseModel):
    """The workspace paths that the case allows and the paths that it ignores."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    allow: tuple[str, ...]
    ignore: tuple[str, ...]
