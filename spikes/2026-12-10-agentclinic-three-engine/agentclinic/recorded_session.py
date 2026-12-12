"""Convert one sanitized recorded session into a reusable eval input."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

INSTRUCTION_FILE = "instruction.md"
METADATA_FILE = "recorded-session.json"
FIXTURE_DIRECTORY = "fixture"
_REQUIRED = ("schema_version", "prompts", "fixture", "fixture_sha256", "declared_source_sha256")


class RecordedSessionError(ValueError):
    """The recorded session is malformed or drifts from its declared hashes."""


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _fixture_digest(path: Path) -> str:
    if path.is_file():
        return _sha256(path.read_bytes())
    if not path.is_dir():
        raise RecordedSessionError(f"Missing fixture: {path.name}")
    digest = hashlib.sha256()
    for member in sorted(item for item in path.rglob("*") if item.is_file()):
        digest.update(str(member.relative_to(path)).encode())
        digest.update(b"\0")
        digest.update(member.read_bytes())
    return digest.hexdigest()


def _declared_digest(session: dict) -> str:
    content = json.dumps(
        {
            "schema_version": session["schema_version"],
            "prompts": session["prompts"],
            "fixture_sha256": session["fixture_sha256"],
        },
        sort_keys=True,
    ).encode()
    return _sha256(content)


def _load(source: Path) -> dict:
    try:
        session = json.loads(source.read_text())
    except json.JSONDecodeError as error:
        raise RecordedSessionError(f"Malformed recorded session: {error.msg}") from error
    missing = [name for name in _REQUIRED if name not in session]
    if missing:
        raise RecordedSessionError(f"Recorded session is missing: {', '.join(missing)}")
    prompts = session["prompts"]
    if not isinstance(prompts, list) or not prompts or not all(
        isinstance(prompt, str) and prompt for prompt in prompts
    ):
        raise RecordedSessionError("Recorded session prompts must be non-empty strings")
    return session


def convert_recorded_session(source: Path, destination: Path) -> dict:
    """Write the instruction, fixture, and sanitized provenance for one session."""
    session = _load(source)
    if _declared_digest(session) != session["declared_source_sha256"]:
        raise RecordedSessionError("declared_source_sha256 does not match the content")
    fixture = source.parent / session["fixture"]
    if _fixture_digest(fixture) != session["fixture_sha256"]:
        raise RecordedSessionError(f"fixture_sha256 does not match {fixture.name}")

    destination.mkdir(parents=True, exist_ok=True)
    (destination / INSTRUCTION_FILE).write_text("\n\n".join(session["prompts"]) + "\n")
    copied = destination / FIXTURE_DIRECTORY
    if copied.exists():
        shutil.rmtree(copied)
    if fixture.is_file():
        copied.mkdir()
        shutil.copy2(fixture, copied / fixture.name)
    else:
        shutil.copytree(fixture, copied)
    metadata = {
        "schema_version": session["schema_version"],
        "source_name": session.get("source_name", source.name),
        "source_sha256": _sha256(source.read_bytes()),
        "prompt_count": len(session["prompts"]),
        "prompt_order_sha256": _sha256(json.dumps(session["prompts"]).encode()),
        "fixture_sha256": session["fixture_sha256"],
    }
    (destination / METADATA_FILE).write_text(json.dumps(metadata, indent=2) + "\n")
    return metadata
