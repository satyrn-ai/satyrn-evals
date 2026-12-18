"""Resolve the host executables that one sandbox phase runs."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from satyrn_evals.sandbox.contract import HostProfile

SEARCH_DIRECTORIES: tuple[str, ...] = ("/run/current-system/sw/bin", "/usr/bin:/bin")
"""The system entries that every sandbox phase adds to the host search path."""


class ToolchainError(ValueError):
    """The host profile cannot supply one declared toolchain."""


def toolchain_executable(host: HostProfile, name: str) -> Path:
    """Return the first runnable executable of one host toolchain."""
    paths = host.toolchain_paths.get(name)
    if paths is None or not paths:
        raise ToolchainError(f"The host profile lacks the {name} toolchain")
    for path in paths:
        if path.is_file() and os.access(path, os.X_OK):
            return path
    raise ToolchainError(f"The {name} toolchain has no executable")


def toolchain_path(host: HostProfile) -> str:
    """Return the PATH value of the agent, verifier, and hardware phases.

    The host profile names the toolchains, so their directories come first.
    The system entries follow, because a tool can need a shell or a loader
    that the profile does not declare. The inference phase keeps its own
    value, because it serves one executable and the directory that holds its
    driver libraries.
    """
    parents = sorted(
        {
            str(path.parent)
            for paths in host.toolchain_paths.values()
            for path in paths
            if path.is_file()
        }
    )
    return os.pathsep.join([*parents, *SEARCH_DIRECTORIES])
