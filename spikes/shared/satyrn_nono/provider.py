"""Nono implementation of the common sandbox provider contract."""

from __future__ import annotations

from pathlib import Path

from satyrn_nono.profile import build_profile, preflight
from satyrn_sandbox.contract import (
    HostProfile,
    NonoProviderConfig,
    ProviderConfigError,
)
from satyrn_sandbox.profile import (
    PreflightResult,
    ProfileRequest,
    write_profile as write_canonical_profile,
)


class NonoProvider:
    def __init__(self, host: HostProfile) -> None:
        self.host = host
        self.config = host.provider_config("nono")
        if not isinstance(self.config, NonoProviderConfig):
            raise ProviderConfigError("The nono section has an invalid configuration")

    def preflight(self) -> PreflightResult:
        return preflight(self.host)

    def write_profile(self, request: ProfileRequest, destination: Path) -> str:
        return write_canonical_profile(
            build_profile(request, self.host), destination
        )

    def create_runner(self):
        from satyrn_nono.process import NonoProcessRunner

        return NonoProcessRunner()

    def package_revision(self) -> str:
        return self.config.package_revision
