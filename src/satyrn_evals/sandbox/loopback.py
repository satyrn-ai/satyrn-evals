"""Reserve the loopback port that one sandbox phase serves."""

from __future__ import annotations

import socket
from typing import cast


def loopback_port() -> int:
    """Return one free loopback port, and release it before it is used.

    A sandbox phase needs the number before it starts, so the bind closes at
    once. The caller owns the race against another process on the same port.
    """
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        # socket.getsockname is untyped in typeshed.
        address = cast("tuple[str, int]", listener.getsockname())
    return address[1]
