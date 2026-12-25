"""Typed access to the Linux-only pidfd members of os and signal."""

from __future__ import annotations

import os
import signal
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable


def open_pidfd(pid: int) -> int:
    """Open one Linux pidfd for a process id."""
    opener = cast(
        "Callable[[int], int]",
        getattr(os, "pidfd_open"),  # noqa: B009 - Linux-only os member on Darwin
    )
    return opener(pid)


def send_pidfd_signal(pidfd: int, sig: int) -> None:
    """Deliver one signal through a Linux pidfd."""
    sender = cast(
        "Callable[[int, int], None]",
        getattr(signal, "pidfd_send_signal"),  # noqa: B009 - Linux-only member
    )
    sender(pidfd, sig)
