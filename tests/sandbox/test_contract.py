from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import override
from unittest.mock import patch

from satyrn_evals.runtime.json import JsonValue
from satyrn_evals.sandbox.contract import load_host_profile
from satyrn_evals.sandbox.pinned import model_pin
from tests.support import as_object


class HostProfileTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.model = self.root / "model.gguf"
        self.model.write_bytes(b"small test model")
        self.digest = hashlib.sha256(self.model.read_bytes()).hexdigest()
        # The synthetic model is not the pinned weights, so the profile names
        # the test digest as the pin. The pin regressions below stop it.
        self.pinned = patch(
            "satyrn_evals.sandbox.contract.model_pin",
            return_value=replace(model_pin(), sha256=self.digest),
        )
        self.pinned.start()

    @override
    def tearDown(self) -> None:
        patch.stopall()
        self.temporary.cleanup()

    def valid_profile(self) -> dict[str, JsonValue]:
        return {
            "schema_version": 2,
            "providers": {"nono": {"package_revision": "0.16.0"}},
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

    def write_profile(self, profile: dict[str, JsonValue]) -> Path:
        path = self.root / "host.json"
        path.write_text(json.dumps(profile))
        return path

    def test_loads_the_nono_host_profile(self) -> None:
        profile = load_host_profile(self.write_profile(self.valid_profile()))
        nono = profile.provider_config("nono")
        self.assertEqual(nono.package_revision, "0.16.0")
        self.assertEqual(profile.model_sha256, self.digest)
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

    def test_rejects_model_digest_mismatch(self) -> None:
        data = self.valid_profile()
        data["model_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "model_sha256"):
            load_host_profile(self.write_profile(data))

    def test_rejects_weights_that_are_not_the_pinned_model(self) -> None:
        """A profile must not run weights other than the pinned ones.

        The public record names the pinned model, so a profile that names
        another file must fail before inference. Alternate weights need an
        explicit SOURCE.json pin change.
        """
        self.pinned.stop()
        try:
            with self.assertRaisesRegex(ValueError, "pinned model"):
                load_host_profile(self.write_profile(self.valid_profile()))
        finally:
            self.pinned.start()

    def test_accepts_the_pinned_model_id(self) -> None:
        """A profile may name the model that it serves."""
        data = self.valid_profile()
        data["model_id"] = model_pin().id

        profile = load_host_profile(self.write_profile(data))

        self.assertEqual(profile.model_sha256, self.digest)
        self.assertEqual(profile.model_path, self.model)

    def test_rejects_a_model_id_that_is_not_the_pinned_model(self) -> None:
        """A profile that names another model must fail before inference."""
        data = self.valid_profile()
        data["model_id"] = "another-model"

        with self.assertRaisesRegex(ValueError, "model_id"):
            load_host_profile(self.write_profile(data))


if __name__ == "__main__":
    unittest.main()
