from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from satyrn_sandbox.contract import (
    ProviderConfigError,
    load_host_profile,
    load_sandbox_declaration,
)


def valid_task() -> dict:
    return {
        "schema_version": 2,
        "id": "satyrn/test-task",
        "source": "SOURCE.json",
        "instruction_parts": ["suite/prompt.md"],
        "base_fixture": "suite/base",
        "hidden_grader": "suite/grader",
        "expected_checks": "suite/expected.json",
        "layout": "suite/layout.json",
        "sandbox": {
            "hardware": "local-qwen",
            "network": "loopback-only",
            "artifacts": ["workspace"],
            "toolchains": ["pi", "python", "llama.cpp"],
        },
    }


class SandboxDeclarationTests(unittest.TestCase):
    def write_task(self, root: Path, task: dict) -> Path:
        path = root / "task.json"
        path.write_text(json.dumps(task))
        return path

    def load(self, task: dict):
        with tempfile.TemporaryDirectory() as temporary:
            return load_sandbox_declaration(self.write_task(Path(temporary), task))

    def test_task_capabilities_do_not_select_a_provider(self) -> None:
        declaration = self.load(valid_task())
        self.assertEqual(declaration.hardware, "local-qwen")
        self.assertEqual(declaration.network, "loopback-only")
        self.assertEqual(declaration.artifacts, ("workspace",))
        self.assertEqual(declaration.toolchains, ("pi", "python", "llama.cpp"))
        self.assertNotIn("provider", valid_task()["sandbox"])

    def test_rejects_provider_in_task_capabilities(self) -> None:
        task = valid_task()
        task["sandbox"]["provider"] = "fence"
        with self.assertRaisesRegex(ValueError, "provider"):
            self.load(task)

    def test_rejects_version_one_task(self) -> None:
        task = valid_task()
        task["schema_version"] = 1
        with self.assertRaisesRegex(ValueError, "schema_version"):
            self.load(task)

    def test_rejects_external_network(self) -> None:
        task = valid_task()
        task["sandbox"]["network"] = "external"
        with self.assertRaisesRegex(ValueError, "loopback-only"):
            self.load(task)

    def test_rejects_missing_toolchains(self) -> None:
        task = valid_task()
        task["sandbox"]["toolchains"] = ["pi", "llama.cpp"]
        with self.assertRaisesRegex(ValueError, "toolchains"):
            self.load(task)

    def test_rejects_engine_specific_permission(self) -> None:
        task = valid_task()
        task["sandbox"]["harbor_allowed_domains"] = ["example.com"]
        with self.assertRaisesRegex(ValueError, "harbor_allowed_domains"):
            self.load(task)


class HostProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.model = self.root / "model.gguf"
        self.model.write_bytes(b"small test model")
        self.digest = hashlib.sha256(self.model.read_bytes()).hexdigest()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def valid_profile(self) -> dict:
        return {
            "schema_version": 2,
            "providers": {
                "fence": {
                    "executable": str(self.root / "fence"),
                    "package_revision": "0.1.68+commit",
                },
                "nono": {"package_revision": "0.16.0"},
            },
            "inference_executable": str(self.root / "llama-server"),
            "inference_package_revision": "b9190+commit",
            "model_path": str(self.model),
            "model_sha256": self.digest,
            "toolchain_paths": {
                "pi": [str(self.root / "pi")],
                "python": [str(self.root / "python")],
                "llama.cpp": [str(self.root / "llama.cpp")],
                "shell": [str(self.root / "shell")],
            },
        }

    def write_profile(self, profile: dict) -> Path:
        path = self.root / "host.json"
        path.write_text(json.dumps(profile))
        return path

    def test_loads_two_provider_host_profile(self) -> None:
        profile = load_host_profile(self.write_profile(self.valid_profile()))
        fence = profile.provider_config("fence")
        nono = profile.provider_config("nono")
        self.assertEqual(fence.executable, self.root / "fence")
        self.assertEqual(fence.package_revision, "0.1.68+commit")
        self.assertEqual(nono.package_revision, "0.16.0")
        self.assertEqual(profile.model_sha256, self.digest)
        self.assertEqual(profile.toolchain_paths["python"], (self.root / "python",))

    def test_loads_fence_only_and_nono_only_profiles(self) -> None:
        for provider in ("fence", "nono"):
            with self.subTest(provider=provider):
                data = self.valid_profile()
                data["providers"] = {provider: data["providers"][provider]}
                profile = load_host_profile(self.write_profile(data))
                self.assertIsNotNone(profile.provider_config(provider))

    def test_accepts_a_declared_node_toolchain(self) -> None:
        data = self.valid_profile()
        data["toolchain_paths"]["node"] = [str(self.root / "node")]
        profile = load_host_profile(self.write_profile(data))
        self.assertEqual(profile.toolchain_paths["node"], (self.root / "node",))

    def test_rejects_an_unknown_toolchain(self) -> None:
        data = self.valid_profile()
        data["toolchain_paths"]["ruby"] = [str(self.root / "ruby")]
        with self.assertRaisesRegex(ValueError, "toolchain_paths"):
            load_host_profile(self.write_profile(data))

    def test_rejects_version_one_host_profile(self) -> None:
        data = self.valid_profile()
        data["schema_version"] = 1
        with self.assertRaisesRegex(ValueError, "schema_version"):
            load_host_profile(self.write_profile(data))

    def test_rejects_unknown_provider_section(self) -> None:
        data = self.valid_profile()
        data["providers"]["docker"] = {"package_revision": "1"}
        with self.assertRaisesRegex(ValueError, "providers"):
            load_host_profile(self.write_profile(data))

    def test_rejects_relative_fence_executable(self) -> None:
        data = self.valid_profile()
        data["providers"]["fence"]["executable"] = "fence"
        with self.assertRaisesRegex(ValueError, "executable"):
            load_host_profile(self.write_profile(data))

    def test_rejects_empty_nono_revision(self) -> None:
        data = self.valid_profile()
        data["providers"]["nono"]["package_revision"] = ""
        with self.assertRaisesRegex(ValueError, "package_revision"):
            load_host_profile(self.write_profile(data))

    def test_rejects_model_digest_mismatch(self) -> None:
        data = self.valid_profile()
        data["model_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "model_sha256"):
            load_host_profile(self.write_profile(data))

    def test_missing_selected_provider_has_a_specific_error(self) -> None:
        data = self.valid_profile()
        del data["providers"]["nono"]
        profile = load_host_profile(self.write_profile(data))
        with self.assertRaisesRegex(ProviderConfigError, "nono"):
            profile.provider_config("nono")


if __name__ == "__main__":
    unittest.main()
