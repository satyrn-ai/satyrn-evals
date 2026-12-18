"""Prove that one recorded session becomes a reusable eval input."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from typing import override

from satyrn_evals.runtime.json import read_json
from satyrn_evals.runtime.recorded_session import (
    RecordedSessionError,
    convert_recorded_session,
)


def payload(
    prompts: list[str], fixture_sha256: str, fixture: str = "fixture.py"
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "source_name": "sanitized-developer-session",
        "prompts": prompts,
        "fixture": fixture,
        "fixture_sha256": fixture_sha256,
    }


def declare(data: dict[str, object]) -> dict[str, object]:
    content = json.dumps(
        {
            "schema_version": data["schema_version"],
            "prompts": data["prompts"],
            "fixture_sha256": data["fixture_sha256"],
        },
        sort_keys=True,
    ).encode()
    data["declared_source_sha256"] = hashlib.sha256(content).hexdigest()
    return data


class RecordedSessionTests(unittest.TestCase):
    temporary: tempfile.TemporaryDirectory[str]
    root: Path
    fixture: Path
    fixture_sha256: str
    source: Path
    destination: Path

    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.fixture = self.root / "fixture.py"
        self.fixture.write_text("print('ok')\n")
        self.fixture_sha256 = hashlib.sha256(self.fixture.read_bytes()).hexdigest()
        self.source = self.root / "session.json"
        self.destination = self.root / "converted"

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def write_source(self, prompts: list[str], fixture: str = "fixture.py") -> None:
        data = payload(prompts, self.fixture_sha256, fixture)
        self.source.write_text(json.dumps(declare(data), indent=2) + "\n")

    def test_conversion_preserves_prompt_order_and_hashes(self) -> None:
        self.write_source(["first prompt", "second prompt", "third prompt"])
        metadata = convert_recorded_session(self.source, self.destination)
        instruction = (self.destination / "instruction.md").read_text()
        self.assertLess(
            instruction.index("first prompt"),
            instruction.index("second prompt"),
        )
        self.assertLess(
            instruction.index("second prompt"),
            instruction.index("third prompt"),
        )
        self.assertEqual(metadata.prompt_count, 3)
        self.assertEqual(metadata.fixture_sha256, self.fixture_sha256)
        self.assertEqual(
            metadata.source_sha256,
            hashlib.sha256(self.source.read_bytes()).hexdigest(),
        )
        self.assertTrue((self.destination / "recorded-session.json").is_file())

    def test_conversion_is_repeatable(self) -> None:
        self.write_source(["first prompt"])
        first = convert_recorded_session(self.source, self.destination)
        second = convert_recorded_session(self.source, self.destination)
        self.assertEqual(first, second)
        self.assertEqual(
            (self.destination / "instruction.md").read_text(),
            "first prompt\n",
        )

    def test_source_hash_mismatch_is_rejected(self) -> None:
        self.write_source(["first prompt"])
        stored = read_json(self.source)
        assert isinstance(stored, dict)
        stored["prompts"] = ["tampered prompt"]
        self.source.write_text(json.dumps(stored, indent=2) + "\n")
        with self.assertRaisesRegex(RecordedSessionError, "source_sha256"):
            convert_recorded_session(self.source, self.destination)

    def test_fixture_hash_mismatch_is_rejected(self) -> None:
        self.write_source(["first prompt"])
        self.fixture.write_text("print('changed')\n")
        with self.assertRaisesRegex(RecordedSessionError, "fixture"):
            convert_recorded_session(self.source, self.destination)

    def test_metadata_makes_no_consent_or_real_user_claim(self) -> None:
        self.write_source(["first prompt"])
        metadata = convert_recorded_session(self.source, self.destination)
        serialized = metadata.model_dump_json().lower()
        self.assertNotIn("consent", serialized)
        self.assertNotIn("real_user", serialized)
        self.assertNotIn("real user", serialized)
        self.assertEqual(metadata.source_name, "sanitized-developer-session")
        self.assertNotIn(str(self.root), serialized)

    def test_an_absolute_fixture_path_is_rejected(self) -> None:
        self.write_source(["first prompt"], fixture="/etc/passwd")

        with self.assertRaisesRegex(RecordedSessionError, "Malformed"):
            convert_recorded_session(self.source, self.destination)

    def test_a_parent_traversal_fixture_path_is_rejected(self) -> None:
        self.write_source(["first prompt"], fixture="../outside.py")

        with self.assertRaisesRegex(RecordedSessionError, "Malformed"):
            convert_recorded_session(self.source, self.destination)

    def test_a_symlinked_fixture_is_rejected(self) -> None:
        outside = self.root / "outside.py"
        outside.write_text("host secret\n")
        self.fixture.unlink()
        self.fixture.symlink_to(outside)
        self.fixture_sha256 = hashlib.sha256(outside.read_bytes()).hexdigest()
        self.write_source(["first prompt"])

        with self.assertRaisesRegex(RecordedSessionError, "symbolic link"):
            convert_recorded_session(self.source, self.destination)

        self.assertFalse((self.destination / "fixture" / "fixture.py").exists())

    def test_an_intermediate_directory_symlink_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            outside = Path(temporary)
            (outside / "secret.py").write_text("host secret\n")
            (self.root / "sub").symlink_to(outside, target_is_directory=True)
            self.fixture_sha256 = hashlib.sha256(
                (outside / "secret.py").read_bytes()
            ).hexdigest()
            self.write_source(["first prompt"], fixture="sub/secret.py")

            with self.assertRaisesRegex(RecordedSessionError, "symbolic link"):
                convert_recorded_session(self.source, self.destination)

        self.assertFalse((self.destination / "fixture" / "secret.py").exists())
        self.assertFalse((self.destination / "fixture" / "sub").exists())

    def test_a_fixture_in_a_plain_subdirectory_is_accepted(self) -> None:
        nested = self.root / "nested"
        nested.mkdir()
        (nested / "secret.py").write_text("fixture content\n")
        self.fixture_sha256 = hashlib.sha256(
            (nested / "secret.py").read_bytes()
        ).hexdigest()
        self.write_source(["first prompt"], fixture="nested/secret.py")

        metadata = convert_recorded_session(self.source, self.destination)

        self.assertEqual(metadata.fixture_sha256, self.fixture_sha256)
        self.assertTrue((self.destination / "fixture" / "secret.py").is_file())


if __name__ == "__main__":
    unittest.main()
