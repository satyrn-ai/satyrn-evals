from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from satyrn_fence.contract import FenceProviderConfig, HostProfile
from satyrn_fence.profile import (
    ProfileRequest,
    build_profile,
    preflight,
    write_profile,
)


class ProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.trial = self.root / "trial"
        self.workspace = self.trial / "workspace"
        self.verifier = self.trial / "verifier"
        self.scratch = self.trial / "scratch"
        self.pi_state = self.trial / "pi"
        self.model = self.root / "model.gguf"
        self.model.write_bytes(b"model")
        self.host = HostProfile(
            providers={
                "fence": FenceProviderConfig(
                    executable=self.root / "fence",
                    package_revision="0.1.68+3e0a1b871bc4187731f55b92de039751214a0032+patch.40dfbb44c019",
                ),
            },
            inference_executable=self.root / "llama-server",
            inference_package_revision="b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
            model_path=self.model,
            model_sha256=hashlib.sha256(b"model").hexdigest(),
            toolchain_paths={
                "pi": (self.root / "pi-runtime",),
                "python": (self.root / "python-runtime",),
                "llama.cpp": (self.root / "llama-runtime",),
                "shell": (self.root / "shell-runtime",),
                "node": (self.root / "node-runtime",),
            },
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def request(self, phase: str, hardware: bool = False) -> ProfileRequest:
        return ProfileRequest(
            phase=phase,
            trial_root=self.trial,
            workspace=self.workspace,
            verifier_root=self.verifier,
            scratch_root=self.scratch,
            pi_state=self.pi_state,
            inference_port=9931,
            hardware=hardware,
        )

    def test_agent_grants_node_for_the_pi_runtime(self) -> None:
        agent = build_profile(self.request("agent"), self.host)
        self.assertIn(str(self.root / "node-runtime"), agent["filesystem"]["allowRead"])
        self.assertIn(
            str(self.root / "node-runtime"), agent["filesystem"]["allowExecute"]
        )
        verifier = build_profile(self.request("verifier"), self.host)
        self.assertNotIn(
            str(self.root / "node-runtime"), verifier["filesystem"]["allowRead"]
        )

    def test_agent_profile_has_only_declared_writes_and_loopback(self) -> None:
        profile = build_profile(self.request("agent"), self.host)
        filesystem = profile["filesystem"]
        self.assertTrue(filesystem["defaultDenyRead"])
        self.assertTrue(filesystem["strictDenyRead"])
        self.assertEqual(
            set(filesystem["allowWrite"]),
            {str(self.workspace), str(self.scratch), str(self.pi_state)},
        )
        self.assertIn(str(self.verifier), filesystem["denyRead"])
        self.assertNotIn(str(self.verifier), filesystem["allowRead"])
        network = profile["network"]
        self.assertEqual(network["allowedDomains"], ["127.0.0.1", "localhost"])
        self.assertEqual(network["defaultAction"], "deny")
        self.assertTrue(network["allowLocalBinding"])
        self.assertTrue(network["allowLocalOutbound"])
        self.assertEqual(network["allowLocalOutboundPorts"], [9931])
        self.assertNotIn(str(self.model), filesystem["allowRead"])
        self.assertNotIn(str(self.root / "llama-runtime"), json.dumps(profile))
        self.assertEqual(profile["devices"]["allow"], [])

    def test_verifier_has_no_inference_credentials_or_network(self) -> None:
        profile = build_profile(self.request("verifier", hardware=False), self.host)
        network = profile["network"]
        self.assertEqual(network["allowedDomains"], [])
        self.assertEqual(network["defaultAction"], "deny")
        self.assertFalse(network["allowLocalBinding"])
        self.assertFalse(network["allowLocalOutbound"])
        self.assertEqual(network["allowLocalOutboundPorts"], [])
        serialized = json.dumps(profile)
        self.assertNotIn(str(self.model), serialized)
        self.assertNotIn(str(self.pi_state), serialized)
        self.assertNotIn("OPENROUTER", serialized)
        self.assertNotIn("API_KEY", serialized)
        self.assertNotIn(str(self.workspace), profile["filesystem"]["allowWrite"])

    def test_declared_toolchains_control_verifier_grants(self) -> None:
        self.host = replace(
            self.host,
            toolchain_paths={
                **self.host.toolchain_paths,
                "node": (self.root / "node-runtime",),
            },
        )
        request = replace(
            self.request("verifier", hardware=False), toolchains=("node",)
        )
        profile = build_profile(request, self.host)
        filesystem = profile["filesystem"]
        self.assertIn(str(self.root / "node-runtime"), filesystem["allowRead"])
        self.assertIn(str(self.root / "node-runtime"), filesystem["allowExecute"])
        self.assertNotIn(str(self.root / "python-runtime"), filesystem["allowExecute"])

    def test_undeclared_toolchain_is_rejected(self) -> None:
        request = replace(
            self.request("verifier", hardware=False), toolchains=("ruby",)
        )
        with self.assertRaisesRegex(ValueError, "toolchain"):
            build_profile(request, self.host)

    def test_profile_digest_is_stable(self) -> None:
        profile = build_profile(self.request("agent"), self.host)
        first = self.root / "first.json"
        second = self.root / "second.json"
        self.assertEqual(write_profile(profile, first), write_profile(profile, second))
        self.assertEqual(
            write_profile(profile, first), hashlib.sha256(first.read_bytes()).hexdigest()
        )

    def test_verifier_snapshot_is_visible_but_read_only(self) -> None:
        profile = build_profile(self.request("verifier", hardware=False), self.host)
        filesystem = profile["filesystem"]
        self.assertEqual(
            set(filesystem["allowWrite"]),
            {
                str(self.verifier / "logs"),
                str(self.verifier / "results"),
                str(self.verifier / "tmp"),
                str(self.verifier / "grader_tests"),
                str(self.verifier / "verifier-workspace"),
            },
        )
        for relative in ("grader_tests", "verifier-workspace"):
            self.assertIn(str(self.verifier / relative), filesystem["denyWrite"])

    def test_only_inference_receives_model_and_gpu_grants(self) -> None:
        with patch("satyrn_fence.profile.platform.system", return_value="Linux"):
            profile = build_profile(self.request("inference", hardware=True), self.host)
        self.assertIn("/dev/nvidia0", profile["devices"]["allow"])
        self.assertIn("/sys", profile["filesystem"]["allowRead"])
        self.assertNotIn("/sys", profile["filesystem"]["allowExecute"])
        self.assertIn(str(self.model), profile["filesystem"]["allowRead"])
        self.assertIn(
            str(self.root / "llama-runtime"), profile["filesystem"]["allowExecute"]
        )
        self.assertEqual(
            set(profile["filesystem"]["allowWrite"]),
            {
                str(self.scratch),
                str(self.trial / "inference.stdout.log"),
                str(self.trial / "inference.stderr.log"),
            },
        )
        self.assertTrue(profile["network"]["allowLocalBinding"])
        self.assertFalse(profile["network"]["allowLocalOutbound"])
        self.assertEqual(profile["network"]["allowedDomains"], [])
        self.assertEqual(profile["network"]["allowLocalOutboundPorts"], [])

    def test_agent_and_verifier_reject_hardware_grants(self) -> None:
        for phase in ("agent", "verifier"):
            with self.subTest(phase=phase):
                with self.assertRaisesRegex(ValueError, "inference"):
                    build_profile(self.request(phase, hardware=True), self.host)

    def test_inference_requires_a_loopback_port(self) -> None:
        request = self.request("inference", hardware=True)
        request = replace(request, inference_port=None)
        with self.assertRaisesRegex(ValueError, "inference port"):
            build_profile(request, self.host)


class PreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.host = HostProfile(
            providers={
                "fence": FenceProviderConfig(
                    executable=self.root / "fence",
                    package_revision="0.1.68+3e0a1b871bc4187731f55b92de039751214a0032+patch.40dfbb44c019",
                ),
            },
            inference_executable=self.root / "llama-server",
            inference_package_revision="b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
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

    def fake_fence(
        self,
        version: str = "0.1.68",
        socat_status: str = "ok",
        feature_exit: int = 0,
        probe_exit: int = 0,
        build_marker: str = "source-pinned+patch.40dfbb44c019",
    ) -> None:
        script = self.root / "fence"
        script.write_text(f"""#!/usr/bin/env python3
import sys
if '--version' in sys.argv:
    print('Version: {version}')
    print('Commit:  3e0a1b871bc4187731f55b92de039751214a0032')
    print('Built:   {build_marker}')
    raise SystemExit(0)
if '--linux-features' in sys.argv:
    print('Bubblewrap                 core sandbox                  ok')
    print('Socat                      proxy bridges                 {socat_status}')
    print('Network namespace          direct network isolation      ok')
    print('Landlock                   extra filesystem enforcement  ok')
    raise SystemExit({feature_exit})
raise SystemExit({probe_exit})
""")
        script.chmod(0o755)

    def test_preflight_accepts_pinned_linux_capabilities(self) -> None:
        self.fake_fence()
        with patch("satyrn_fence.profile.platform.system", return_value="Linux"):
            result = preflight(self.host)
        self.assertEqual(result.version, "0.1.68")
        self.assertIn("Network namespace", result.capabilities)
        self.assertIn("Socat", result.capabilities)

    def test_preflight_rejects_package_revision_drift(self) -> None:
        self.fake_fence()
        provider = self.host.provider_config("fence")
        self.host = replace(
            self.host,
            providers={
                "fence": FenceProviderConfig(
                    provider.executable,
                    "0.1.68+3e0a1b871bc4187731f55b92de039751214a0032",
                ),
            },
        )
        with self.assertRaisesRegex(RuntimeError, "revision"):
            preflight(self.host)

    def test_preflight_rejects_missing_patch_build_marker(self) -> None:
        self.fake_fence(build_marker="source-pinned")
        with self.assertRaisesRegex(RuntimeError, "build marker"):
            preflight(self.host)

    def test_preflight_rejects_version_mismatch(self) -> None:
        self.fake_fence(version="0.1.67")
        with patch("satyrn_fence.profile.platform.system", return_value="Linux"):
            with self.assertRaisesRegex(RuntimeError, "version"):
                preflight(self.host)

    def test_preflight_rejects_missing_loopback_capability(self) -> None:
        self.fake_fence(socat_status="unavailable")
        with patch("satyrn_fence.profile.platform.system", return_value="Linux"):
            with self.assertRaisesRegex(RuntimeError, "Socat"):
                preflight(self.host)

    def test_preflight_rejects_nonzero_feature_probe(self) -> None:
        self.fake_fence(feature_exit=1)
        with patch("satyrn_fence.profile.platform.system", return_value="Linux"):
            with self.assertRaisesRegex(RuntimeError, "exit"):
                preflight(self.host)

    def test_preflight_rejects_relative_executable(self) -> None:
        with self.assertRaisesRegex(ValueError, "absolute"):
            preflight(replace(
                self.host,
                providers={
                    "fence": FenceProviderConfig(
                        Path("fence"),
                        self.host.provider_config("fence").package_revision,
                    ),
                },
            ))

    def test_failed_preflight_does_not_start_agent(self) -> None:
        self.fake_fence(feature_exit=1)
        agent = Mock()
        with patch("satyrn_fence.profile.platform.system", return_value="Linux"):
            with self.assertRaises(RuntimeError):
                preflight(self.host)
        agent.assert_not_called()

    def test_macos_preflight_uses_seatbelt_probe(self) -> None:
        self.fake_fence()
        with patch("satyrn_fence.profile.platform.system", return_value="Darwin"):
            result = preflight(self.host)
        self.assertIn("seatbelt", result.capabilities)
        self.assertIn("loopback-only", result.capabilities)

    def test_macos_preflight_rejects_failed_seatbelt_probe(self) -> None:
        self.fake_fence(probe_exit=1)
        with patch("satyrn_fence.profile.platform.system", return_value="Darwin"):
            with self.assertRaisesRegex(RuntimeError, "exit"):
                preflight(self.host)


if __name__ == "__main__":
    unittest.main()
