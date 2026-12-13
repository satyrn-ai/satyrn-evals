from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from satyrn_fence.contract import FenceProviderConfig, HostProfile
from satyrn_fence.profile import build_profile
from satyrn_fence.provider import FenceProvider
from satyrn_sandbox.profile import ProfileRequest, write_profile


class FenceProviderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.executable = self.root / "fence"
        self.revision = "0.1.68+3e0a1b871bc4187731f55b92de039751214a0032"
        self.host = HostProfile(
            providers={
                "fence": FenceProviderConfig(self.executable, self.revision),
            },
            inference_executable=self.root / "llama-server",
            inference_package_revision="b9190+commit",
            model_path=self.root / "model.gguf",
            model_sha256="0" * 64,
            toolchain_paths={
                "pi": (),
                "python": (),
                "llama.cpp": (),
                "shell": (),
            },
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def request(self) -> ProfileRequest:
        return ProfileRequest(
            phase="agent",
            trial_root=self.root / "trial",
            workspace=self.root / "workspace",
            verifier_root=self.root / "verifier",
            scratch_root=self.root / "scratch",
            pi_state=self.root / "pi",
            inference_port=9931,
            hardware=False,
        )

    def test_verifier_may_read_the_workspace(self) -> None:
        """The grader imports the code under test from the workspace.

        Fence permits reads unless a rule denies them, so this test guards the
        deny list. A provider with a strict allowlist needs a grant instead;
        the Nono suite guards that side of the same contract.
        """
        profile = build_profile(
            replace(self.request(), phase="verifier"), self.host
        )
        deny_read = profile.get("denyRead") or profile.get("deny_read") or []
        self.assertNotIn(str(self.root / "workspace"), deny_read)

    def test_package_revision_comes_from_selected_host_provider(self) -> None:
        provider = FenceProvider(self.host)
        self.assertEqual(provider.package_revision(), self.revision)

    def test_runner_uses_configured_absolute_executable(self) -> None:
        runner = FenceProvider(self.host).create_runner()
        self.assertEqual(runner.fence_executable, self.executable)

    def test_profile_digest_matches_canonical_writer(self) -> None:
        provider = FenceProvider(self.host)
        expected = write_profile(
            build_profile(self.request(), self.host), self.root / "expected.json"
        )
        actual = provider.write_profile(self.request(), self.root / "actual.json")
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
