"""Check that one selected inference server can load one selected model."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from satyrn_evals.sandbox.inference import LocalModelServer
from satyrn_evals.sandbox.loopback import loopback_port
from satyrn_evals.sandbox.profile import ProfileRequest
from satyrn_evals.sandbox.provider import create_provider

if TYPE_CHECKING:
    from satyrn_evals.sandbox.contract import HostProfile, ProviderName
    from satyrn_evals.sandbox.model_profile import ModelProfile

READY_TIMEOUT_SECONDS: float = 300.0
"""The server readiness timeout used by one model-load check."""


@dataclass(frozen=True)
class InferenceCheckResult:
    """The identity that one successful inference load check proved."""

    model: str
    inference_package_revision: str


async def check_inference(  # noqa: PLR0913, PLR0917 - one check names its inputs
    provider_name: ProviderName,
    host: HostProfile,
    model: ModelProfile,
) -> InferenceCheckResult:
    """Start the selected server and model, wait for readiness, then stop them."""
    provider = create_provider(provider_name, host)
    with tempfile.TemporaryDirectory(
        prefix=f"satyrn-{provider_name}-inference-check-"
    ) as temporary:
        root = Path(temporary)
        workspace = root / "workspace"
        scratch = root / "scratch"
        verifier = root / "verifier"
        for path in (workspace, scratch, verifier):
            path.mkdir(parents=True)
        port = loopback_port()
        inference_profile = root / "inference.json"
        provider.preflight()
        provider.write_profile(
            ProfileRequest(
                phase="inference",
                trial_root=root,
                workspace=workspace,
                verifier_root=verifier,
                scratch_root=scratch,
                pi_state=None,
                inference_port=port,
                hardware=True,
                model_path=model.path,
            ),
            inference_profile,
        )
        server = await LocalModelServer.start(
            host,
            model,
            provider.create_runner(),
            inference_profile,
            root,
            port,
            ready_timeout_seconds=READY_TIMEOUT_SECONDS,
        )
        try:
            return InferenceCheckResult(
                model=model.pin.id,
                inference_package_revision=host.inference_package_revision,
            )
        finally:
            await server.close()
