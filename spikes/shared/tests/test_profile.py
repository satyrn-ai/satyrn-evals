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
                    package_revision="0.1.68+3e0a1b871bc4187731f55b92de039751214a0032",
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
            },
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def request(self, phase: str, hardware: bool = True) -> ProfileRequest:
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
        self.assertEqual(network["allowedDomains"], [])
        self.assertEqual(network["defaultAction"], "deny")
        self.assertTrue(network["allowLocalBinding"])
        self.assertTrue(network["allowLocalOutbound"])
        self.assertEqual(network["allowLocalOutboundPorts"], [9931])
        self.assertIn(str(self.model), filesystem["allowRead"])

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

    def test_profile_digest_is_stable(self) -> None:
        profile = build_profile(self.request("agent"), self.host)
        first = self.root / "first.json"
        second = self.root / "second.json"
        self.assertEqual(write_profile(profile, first), write_profile(profile, second))
        self.assertEqual(
            write_profile(profile, first), hashlib.sha256(first.read_bytes()).hexdigest()
        )

    def test_gpu_devices_and_model_require_hardware(self) -> None:
        with patch("satyrn_fence.profile.platform.system", return_value="Linux"):
            enabled = build_profile(self.request("agent", hardware=True), self.host)
            disabled = build_profile(self.request("agent", hardware=False), self.host)
        self.assertIn("/dev/nvidia0", enabled["devices"]["allow"])
        self.assertNotIn("/dev/nvidia0", disabled["devices"]["allow"])
        self.assertNotIn(str(self.model), disabled["filesystem"]["allowRead"])


class PreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.host = HostProfile(
            providers={
                "fence": FenceProviderConfig(
                    executable=self.root / "fence",
                    package_revision="0.1.68+3e0a1b871bc4187731f55b92de039751214a0032",
                ),
            },
            inference_executable=self.root / "llama-server",
            inference_package_revision="b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
            model_path=self.root / "model.gguf",
            model_sha256="0" * 64,
            toolchain_paths={"pi": (), "python": (), "llama.cpp": ()},
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def fake_fence(
        self,
        version: str = "0.1.68",
        socat_status: str = "ok",
        feature_exit: int = 0,
    ) -> None:
        script = self.root / "fence"
        script.write_text(f"""#!/usr/bin/env python3
import sys
if '--version' in sys.argv:
    print('Version: {version}')
    print('Commit:  3e0a1b871bc4187731f55b92de039751214a0032')
    raise SystemExit(0)
if '--linux-features' in sys.argv:
    print('Bubblewrap                 core sandbox                  ok')
    print('Socat                      proxy bridges                 {socat_status}')
    print('Network namespace          direct network isolation      ok')
    print('Landlock                   extra filesystem enforcement  ok')
    raise SystemExit({feature_exit})
raise SystemExit(0)
""")
        script.chmod(0o755)

    def test_preflight_accepts_pinned_linux_capabilities(self) -> None:
        self.fake_fence()
        with patch("satyrn_fence.profile.platform.system", return_value="Linux"):
            result = preflight(self.host)
        self.assertEqual(result.fence_version, "0.1.68")
        self.assertIn("Network namespace", result.capabilities)
        self.assertIn("Socat", result.capabilities)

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


if __name__ == "__main__":
    unittest.main()
