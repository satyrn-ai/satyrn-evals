"""Convert one sanitized recorded session into a reusable eval input."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import PurePath
from typing import TYPE_CHECKING, Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from satyrn_evals.cases.model import (  # noqa: TC001 # Pydantic resolves it.
    RelativePosixPath,
    Sha256Hex,
)
from satyrn_evals.cases.registry import content_hash
from satyrn_evals.runtime.json import read_json
from satyrn_evals.sandbox.transfer import (
    copy_declared_file,
    copy_declared_tree,
    resolve_declared_path,
)

if TYPE_CHECKING:
    from pathlib import Path

INSTRUCTION_FILE: str = "instruction.md"
"""The instruction file that the conversion writes."""

METADATA_FILE: str = "recorded-session.json"
"""The sanitized provenance file that the conversion writes."""

FIXTURE_DIRECTORY: str = "fixture"
"""The fixture directory that the conversion writes."""

type NonEmptyText = Annotated[str, Field(min_length=1)]
"""A text value that a recorded session never leaves empty."""


class RecordedSessionError(ValueError):
    """The session is malformed, drifts, or overlaps an input."""


class RecordedSession(BaseModel):
    """The sanitized source session, parsed at the file boundary."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: int
    source_name: str | None = None
    prompts: Annotated[tuple[NonEmptyText, ...], Field(min_length=1)]
    fixture: RelativePosixPath
    fixture_sha256: Sha256Hex
    declared_source_sha256: Sha256Hex


class RecordedSessionMetadata(BaseModel):
    """The sanitized provenance that the conversion writes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: int
    source_name: str
    source_sha256: Sha256Hex
    prompt_count: int
    prompt_order_sha256: Sha256Hex
    fixture_sha256: Sha256Hex


def _sha256(content: bytes) -> Sha256Hex:
    return hashlib.sha256(content).hexdigest()


def _fixture_digest(path: Path) -> Sha256Hex:
    if path.is_file():
        # An existing session declares the plain sha256 of one fixture file,
        # while content_hash hashes a directory. Keep both declared forms.
        return _sha256(path.read_bytes())
    if not path.is_dir():
        raise RecordedSessionError(f"Missing fixture: {path.name}")
    return content_hash(path)


def _declared_digest(session: RecordedSession) -> Sha256Hex:
    content = json.dumps(
        {
            "schema_version": session.schema_version,
            "prompts": list(session.prompts),
            "fixture_sha256": session.fixture_sha256,
        },
        sort_keys=True,
    ).encode()
    return _sha256(content)


def _load(source: Path) -> RecordedSession:
    try:
        return RecordedSession.model_validate(read_json(source))
    except json.JSONDecodeError as error:
        raise RecordedSessionError(
            f"Malformed recorded session: {error.msg}"
        ) from error
    except ValidationError as error:
        raise RecordedSessionError(f"Malformed recorded session: {error}") from error


def _reject_fixture_links(source: Path, fixture: Path) -> None:
    """Refuse a link in any fixture path component or a fixture outside it.

    The lexical guard rejects an absolute path and `..`, but a link in an
    intermediate component still escapes the session. Every component is
    tested with `lstat`, and the resolved path must stay below the resolved
    session directory, before any digest or copy reads the fixture.
    """
    session = source.parent
    relative = fixture.relative_to(session)
    current = session
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise RecordedSessionError(
                f"The fixture path holds a symbolic link: {relative.as_posix()}"
            )
    if not fixture.resolve().is_relative_to(session.resolve()):
        raise RecordedSessionError(
            f"The fixture resolves outside the session: {relative.as_posix()}"
        )


def _overlaps(first: Path, second: Path) -> bool:
    """Return whether two paths are equal or one contains the other."""
    return (
        first == second or first.is_relative_to(second) or second.is_relative_to(first)
    )


def _reject_same_inode_aliases(
    source: Path,
    fixture: Path,
    source_path: Path,
    fixture_path: Path,
    outputs: tuple[tuple[str, Path], ...],
) -> None:
    """Refuse existing outputs that share an inode with an input."""
    for role, input_path in (("source", source_path), ("fixture", fixture_path)):
        try:
            input_path.stat()
        except OSError as error:
            raise RecordedSessionError(
                f"Cannot inspect the {role} path for aliases: {error}"
            ) from error
    for name, output in outputs:
        try:
            output.stat()
        except FileNotFoundError:
            continue
        except OSError as error:
            raise RecordedSessionError(
                f"Cannot inspect the conversion output {name} for aliases: {error}"
            ) from error
        try:
            if output.samefile(source_path):
                raise RecordedSessionError(
                    f"The conversion output {name} aliases the source session: "
                    f"{source.name}"
                )
            if output.samefile(fixture_path):
                raise RecordedSessionError(
                    f"The conversion output {name} aliases the fixture: {fixture.name}"
                )
        except OSError as error:
            raise RecordedSessionError(
                f"Cannot inspect the conversion output {name} for aliases: {error}"
            ) from error


def _reject_output_overlaps(source: Path, fixture: Path, destination: Path) -> None:
    """Refuse every output that could overwrite or remove an input."""
    source_path = source.resolve()
    fixture_path = fixture.resolve()
    outputs = (
        (INSTRUCTION_FILE, (destination / INSTRUCTION_FILE).resolve()),
        (FIXTURE_DIRECTORY, (destination / FIXTURE_DIRECTORY).resolve()),
        (METADATA_FILE, (destination / METADATA_FILE).resolve()),
    )
    for name, output in outputs:
        if _overlaps(source_path, output):
            raise RecordedSessionError(
                f"The conversion output {name} overlaps the source session: "
                f"{source.name}"
            )
    for name, output in outputs:
        if _overlaps(fixture_path, output):
            raise RecordedSessionError(
                f"The conversion output {name} overlaps the fixture: {fixture.name}"
            )
    _reject_same_inode_aliases(source, fixture, source_path, fixture_path, outputs)
    if _overlaps(fixture_path, destination.resolve()):
        raise RecordedSessionError(
            f"The destination overlaps the input fixture: {destination}"
        )


def convert_recorded_session(
    source: Path, destination: Path
) -> RecordedSessionMetadata:
    """Write the instruction, fixture, and sanitized provenance for one session."""
    session = _load(source)
    if _declared_digest(session) != session.declared_source_sha256:
        raise RecordedSessionError("declared_source_sha256 does not match the content")
    fixture = resolve_declared_path(source.parent, PurePath(session.fixture))
    _reject_fixture_links(source, fixture)
    if _fixture_digest(fixture) != session.fixture_sha256:
        raise RecordedSessionError(f"fixture_sha256 does not match {fixture.name}")
    _reject_output_overlaps(source, fixture, destination)

    destination.mkdir(parents=True, exist_ok=True)
    (destination / INSTRUCTION_FILE).write_text("\n\n".join(session.prompts) + "\n")
    copied = destination / FIXTURE_DIRECTORY
    if copied.exists():
        shutil.rmtree(copied)
    if fixture.is_file():
        copied.mkdir()
        copy_declared_file(fixture, copied / fixture.name)
    else:
        copy_declared_tree(fixture, copied)
    source_name = (
        session.source_name if session.source_name is not None else source.name
    )
    metadata = RecordedSessionMetadata(
        schema_version=session.schema_version,
        source_name=source_name,
        source_sha256=_sha256(source.read_bytes()),
        prompt_count=len(session.prompts),
        prompt_order_sha256=_sha256(json.dumps(list(session.prompts)).encode()),
        fixture_sha256=session.fixture_sha256,
    )
    (destination / METADATA_FILE).write_text(metadata.model_dump_json(indent=2) + "\n")
    return metadata


def write_recorded_session(  # noqa: PLR0913 - shared session writer
    source: Path,
    fixture: Path,
    prompts: tuple[NonEmptyText, ...],
    destination: Path,
    *,
    schema_version: int = 1,
    source_name: str | None = None,
) -> RecordedSessionMetadata:
    """Write the instruction, fixture copy, and hashes for sanitized prompts."""
    if not prompts:
        raise RecordedSessionError("A recorded session needs at least one prompt")
    _reject_output_overlaps(source, fixture, destination)
    fixture_sha256 = _fixture_digest(fixture)
    destination.mkdir(parents=True, exist_ok=True)
    (destination / INSTRUCTION_FILE).write_text("\n\n".join(prompts) + "\n")
    copied = destination / FIXTURE_DIRECTORY
    if copied.exists():
        shutil.rmtree(copied)
    if fixture.is_file():
        copied.mkdir()
        copy_declared_file(fixture, copied / fixture.name)
    else:
        copy_declared_tree(fixture, copied)
    metadata = RecordedSessionMetadata(
        schema_version=schema_version,
        source_name=source_name if source_name is not None else source.name,
        source_sha256=_sha256(source.read_bytes()),
        prompt_count=len(prompts),
        prompt_order_sha256=_sha256(json.dumps(list(prompts)).encode()),
        fixture_sha256=fixture_sha256,
    )
    (destination / METADATA_FILE).write_text(metadata.model_dump_json(indent=2) + "\n")
    return metadata
