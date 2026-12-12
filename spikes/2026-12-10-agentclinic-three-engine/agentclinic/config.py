"""Parse the explicit engine and sandbox configuration."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from satyrn_sandbox.contract import ProviderName

DEFAULT_HOST_PROFILE = (
    Path(__file__).resolve().parents[2] / "shared" / "host-profile.local.json"
)


@dataclass(frozen=True)
class EngineConfig:
    sandbox_provider: ProviderName
    host_profile_path: Path


def parse_engine_args(argv: Sequence[str] | None = None) -> EngineConfig:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sandbox", required=True, choices=("fence", "nono"))
    parser.add_argument(
        "--host-profile",
        type=Path,
        default=DEFAULT_HOST_PROFILE,
    )
    arguments = parser.parse_args(argv)
    return EngineConfig(arguments.sandbox, arguments.host_profile)
