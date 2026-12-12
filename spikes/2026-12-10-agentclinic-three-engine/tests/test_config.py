from __future__ import annotations

import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

from agentclinic.config import EngineConfig, parse_engine_args


class EngineConfigTests(unittest.TestCase):
    def test_sandbox_is_required(self) -> None:
        with self.assertRaises(SystemExit):
            parse_engine_args([])

    def test_accepts_only_exact_provider_values(self) -> None:
        for provider in ("fence", "nono"):
            with self.subTest(provider=provider):
                config = parse_engine_args(["--sandbox", provider])
                self.assertEqual(config.sandbox_provider, provider)
        with self.assertRaises(SystemExit):
            parse_engine_args(["--sandbox", "docker"])

    def test_host_profile_defaults_to_shared_local_file(self) -> None:
        config = parse_engine_args(["--sandbox", "fence"])
        expected = (
            Path(__file__).resolve().parents[2]
            / "shared"
            / "host-profile.local.json"
        )
        self.assertEqual(config.host_profile_path, expected)

    def test_host_profile_override(self) -> None:
        override = Path("/tmp/host-profile.json")
        config = parse_engine_args([
            "--sandbox", "nono", "--host-profile", str(override),
        ])
        self.assertEqual(config.host_profile_path, override)
        self.assertIsInstance(config, EngineConfig)
        with self.assertRaises(FrozenInstanceError):
            config.sandbox_provider = "fence"

    def test_agent_defaults_to_pi(self) -> None:
        config = parse_engine_args(["--sandbox", "fence"])
        self.assertEqual(config.agent.name, "pi")
        self.assertTrue(config.agent.requires_inference)

    def test_agent_accepts_the_deterministic_substitute(self) -> None:
        config = parse_engine_args([
            "--sandbox", "fence", "--agent", "deterministic-substitute",
        ])
        self.assertEqual(config.agent.name, "deterministic-substitute")
        self.assertFalse(config.agent.requires_inference)

    def test_unknown_agent_is_rejected(self) -> None:
        with self.assertRaises(SystemExit):
            parse_engine_args(["--sandbox", "fence", "--agent", "codex"])


if __name__ == "__main__":
    unittest.main()
