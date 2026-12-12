"""Harbor 0.28 environment selector for Fence."""

from pathlib import Path

from satyrn_fence.provider import FenceProvider
from satyrn_sandbox.contract import load_host_profile
from satyrn_sandbox.harbor_environment import SandboxEnvironment


class FenceEnvironment(SandboxEnvironment):
    def __init__(self, *args, host_profile_path: str | Path | None = None, **kwargs) -> None:
        path = Path(host_profile_path) if host_profile_path else (
            Path(__file__).resolve().parents[1] / "host-profile.local.json"
        )
        host = load_host_profile(path)
        super().__init__(
            *args,
            provider=FenceProvider(host),
            host=host,
            host_profile_path=path,
            provider_name="fence",
            **kwargs,
        )

    @staticmethod
    def type() -> str:
        return "fence"
