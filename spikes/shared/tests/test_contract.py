from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from satyrn_fence.contract import load_host_profile, load_sandbox_declaration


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
            "provider": "fence",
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

    def test_loads_version_two_fence_declaration(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            declaration = load_sandbox_declaration(
                self.write_task(Path(temporary), valid_task())
            )
        self.assertEqual(declaration.provider, "fence")
        self.assertEqual(declaration.hardware, "local-qwen")
        self.assertEqual(declaration.network, "loopback-only")
        self.assertEqual(declaration.artifacts, ("workspace",))
        self.assertEqual(
            declaration.toolchains, ("pi", "python", "llama.cpp")
        )

    def test_rejects_version_one_task(self) -> None:
        task = valid_task()
        task["schema_version"] = 1
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(ValueError, "schema_version"):
                load_sandbox_declaration(self.write_task(Path(temporary), task))

    def test_rejects_unknown_provider(self) -> None:
        task = valid_task()
        task["sandbox"]["provider"] = "docker"
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(ValueError, "fence"):
                load_sandbox_declaration(self.write_task(Path(temporary), task))

    def test_rejects_external_network(self) -> None:
        task = valid_task()
        task["sandbox"]["network"] = "external"
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(ValueError, "loopback-only"):
                load_sandbox_declaration(self.write_task(Path(temporary), task))

    def test_rejects_engine_specific_permission(self) -> None:
        task = valid_task()
        task["sandbox"]["harbor_allowed_domains"] = ["example.com"]
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(ValueError, "harbor_allowed_domains"):
                load_sandbox_declaration(self.write_task(Path(temporary), task))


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
            "schema_version": 1,
            "fence_executable": str(self.root / "fence"),
            "fence_package_revision": "0.1.68+commit",
            "inference_executable": str(self.root / "llama-server"),
            "inference_package_revision": "b9190+commit",
            "model_path": str(self.model),
            "model_sha256": self.digest,
            "toolchain_paths": {
                "pi": [str(self.root / "pi")],
                "python": [str(self.root / "python")],
                "llama.cpp": [str(self.root / "llama.cpp")],
            },
        }

    def write_profile(self, profile: dict) -> Path:
        path = self.root / "host.json"
        path.write_text(json.dumps(profile))
        return path

    def test_loads_absolute_host_profile(self) -> None:
        profile = load_host_profile(self.write_profile(self.valid_profile()))
        self.assertEqual(profile.fence_executable, self.root / "fence")
        self.assertEqual(profile.model_sha256, self.digest)
        self.assertEqual(profile.toolchain_paths["python"], (self.root / "python",))

    def test_rejects_relative_fence_executable(self) -> None:
        data = self.valid_profile()
        data["fence_executable"] = "fence"
        with self.assertRaisesRegex(ValueError, "fence_executable"):
            load_host_profile(self.write_profile(data))

    def test_rejects_model_digest_mismatch(self) -> None:
        data = self.valid_profile()
        data["model_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "model_sha256"):
            load_host_profile(self.write_profile(data))


if __name__ == "__main__":
    unittest.main()
