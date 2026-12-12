"""Fence implementation of the common sandbox provider contract."""

from __future__ import annotations

from pathlib import Path

from satyrn_fence.contract import (
    FenceProviderConfig,
    HostProfile,
    ProviderConfigError,
)
from satyrn_fence.process import FenceProcessRunner
from satyrn_fence.profile import build_profile, preflight
from satyrn_sandbox.profile import (
    PreflightResult,
    ProfileRequest,
    write_profile as write_canonical_profile,
)


class FenceProvider:
    def __init__(self, host: HostProfile) -> None:
        self.host = host
        self.config = host.provider_config("fence")
        if not isinstance(self.config, FenceProviderConfig):
            raise ProviderConfigError("The fence section has an invalid configuration")

    def preflight(self) -> PreflightResult:
        return preflight(self.host)

    def write_profile(self, request: ProfileRequest, destination: Path) -> str:
        return write_canonical_profile(
            build_profile(request, self.host), destination
        )

    def create_runner(self) -> FenceProcessRunner:
        return FenceProcessRunner(self.config.executable)

    def package_revision(self) -> str:
        return self.config.package_revision
