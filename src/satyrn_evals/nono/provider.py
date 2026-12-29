"""Nono implementation of the common sandbox provider contract."""

from __future__ import annotations

from typing import TYPE_CHECKING

from satyrn_evals.nono.process import NonoProcessRunner
from satyrn_evals.nono.profile import build_profile, preflight
from satyrn_evals.sandbox.profile import (
    PreflightResult,
    ProfileRequest,
)
from satyrn_evals.sandbox.profile import write_profile as write_canonical_profile

if TYPE_CHECKING:
    from pathlib import Path

    from satyrn_evals.sandbox.contract import HostProfile, NonoProviderConfig


class NonoProvider:
    def __init__(self, host: HostProfile) -> None:
        self.host = host
        self.config: NonoProviderConfig = host.provider_config("nono")

    def preflight(self, trial_root: Path) -> PreflightResult:
        return preflight(self.host, trial_root)

    def write_profile(self, request: ProfileRequest, destination: Path) -> str:
        return write_canonical_profile(build_profile(request, self.host), destination)

    def create_runner(self) -> NonoProcessRunner:
        return NonoProcessRunner()

    def package_revision(self) -> str:
        return self.config.package_revision
