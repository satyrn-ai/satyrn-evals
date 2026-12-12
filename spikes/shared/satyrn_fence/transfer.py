"""Compatibility aliases for provider-neutral artifact transfer."""

from satyrn_sandbox.transfer import (
    copy_declared_file,
    copy_declared_tree,
    resolve_declared_path,
    snapshot_agent_workspace,
)

__all__ = [
    "copy_declared_file",
    "copy_declared_tree",
    "resolve_declared_path",
    "snapshot_agent_workspace",
]
