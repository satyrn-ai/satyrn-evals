"""Select a sandbox provider for the calculator Harbor task."""

from __future__ import annotations

from satyrn_fence.harbor_environment import FenceEnvironment
from satyrn_nono.harbor_environment import NonoEnvironment


class FenceCalculatorEnvironment(FenceEnvironment):
    """Fence environment whose verifier also runs the Node runtime."""

    verifier_toolchains = ("python", "node")


class NonoCalculatorEnvironment(NonoEnvironment):
    """Nono environment whose verifier also runs the Node runtime."""

    verifier_toolchains = ("python", "node")
