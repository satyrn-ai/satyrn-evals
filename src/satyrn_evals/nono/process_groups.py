"""Track and stop worker and command process groups."""

from __future__ import annotations

import os
import signal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


def read_process_group(path: Path) -> int | None:
    try:
        value = path.read_text().strip()
    except FileNotFoundError:
        return None
    if not value:
        return None
    group = int(value.splitlines()[0])
    if group <= 0:
        raise ValueError(f"Invalid process group: {group}")
    return group


def kill_process_groups(groups: set[int]) -> None:
    """Kill each declared group and report cleanup failures together."""
    errors: list[str] = []
    current_group = os.getpgid(os.getpid())
    for group in sorted(groups, reverse=True):
        if group == current_group:
            raise ValueError("Refusing to kill the runner's own process group")
        try:
            os.killpg(group, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError as error:
            errors.append(f"process group {group}: {error}")
    if errors:
        raise OSError("; ".join(errors))
