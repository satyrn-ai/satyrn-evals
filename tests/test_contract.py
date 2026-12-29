from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import override
from unittest.mock import patch

from satyrn_evals.runtime.json import JsonValue
from satyrn_evals.sandbox.contract import load_host_profile
from tests.support import as_object


class HostProfileTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    @override
    def tearDown(self) -> None:
        patch.stopall()
        self.temporary.cleanup()

    def valid_profile(self) -> dict[str, JsonValue]:
        return {
            "schema_version": 3,
            "providers": {"nono": {"package_revision": "0.16.0+satyrn.1"}},
            "inference_executable": str(self.root / "llama-server"),
            "inference_package_revision": "b9190+commit",
            "toolchain_paths": {
                "pi": [str(self.root / "pi")],
                "python": [str(self.root / "python")],
                "llama.cpp": [str(self.root / "llama.cpp")],
                "shell": [str(self.root / "shell")],
            },
        }

    def write_profile(self, profile: dict[str, JsonValue]) -> Path:
        path = self.root / "host.json"
        path.write_text(json.dumps(profile))
        return path

    def test_loads_the_nono_host_profile(self) -> None:
        profile = load_host_profile(self.write_profile(self.valid_profile()))
        nono = profile.provider_config("nono")
        self.assertEqual(nono.package_revision, "0.16.0+satyrn.1")
        self.assertEqual(profile.toolchain_paths["python"], (self.root / "python",))

    def test_accepts_a_declared_node_toolchain(self) -> None:
        data = self.valid_profile()
        as_object(data["toolchain_paths"])["node"] = [str(self.root / "node")]
        profile = load_host_profile(self.write_profile(data))
        self.assertEqual(profile.toolchain_paths["node"], (self.root / "node",))

    def test_rejects_an_unknown_toolchain(self) -> None:
        data = self.valid_profile()
        as_object(data["toolchain_paths"])["ruby"] = [str(self.root / "ruby")]
        with self.assertRaisesRegex(ValueError, "toolchain_paths"):
            load_host_profile(self.write_profile(data))

    def test_rejects_version_one_host_profile(self) -> None:
        data = self.valid_profile()
        data["schema_version"] = 1
        with self.assertRaisesRegex(ValueError, "schema_version"):
            load_host_profile(self.write_profile(data))

    def test_rejects_unknown_provider_section(self) -> None:
        data = self.valid_profile()
        as_object(data["providers"])["docker"] = {"package_revision": "1"}
        with self.assertRaisesRegex(ValueError, "providers"):
            load_host_profile(self.write_profile(data))

    def test_rejects_empty_nono_revision(self) -> None:
        data = self.valid_profile()
        as_object(as_object(data["providers"])["nono"])["package_revision"] = ""
        with self.assertRaisesRegex(ValueError, "package_revision"):
            load_host_profile(self.write_profile(data))

    def test_rejects_a_schema_version_two_host_profile(self) -> None:
        data = self.valid_profile()
        data["schema_version"] = 2
        with self.assertRaisesRegex(
            ValueError,
            "schema version 3 host profile.*schema version 1 model profile",
        ):
            load_host_profile(self.write_profile(data))

    def test_rejects_model_fields_on_a_schema_version_three_host_profile(self) -> None:
        for field in ("model_path", "model_sha256", "model_id"):
            data = self.valid_profile()
            data[field] = "value"
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "model"):
                load_host_profile(self.write_profile(data))


if __name__ == "__main__":
    unittest.main()
