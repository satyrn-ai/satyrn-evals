"""Index local raw evidence files with relative paths, sizes, and SHA-256."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

_HASH_CHUNK_BYTES: int = 8 * 1024 * 1024


@dataclass(frozen=True)
class EvidenceEntry:
    """One regular file in a local raw evidence index."""

    path: str
    size: int
    sha256: str


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(_HASH_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _raise_walk_error(error: OSError) -> None:
    raise error


def index_evidence(root: Path) -> tuple[EvidenceEntry, ...]:
    """Return sorted index entries for every regular file below one root."""
    resolved = root.resolve()
    if not resolved.is_dir():
        raise ValueError(f"Evidence root is not a directory: {root}")
    entries: list[EvidenceEntry] = []
    for directory, names, filenames in os.walk(
        resolved, onerror=_raise_walk_error, followlinks=False
    ):
        directory_path = Path(directory)
        names[:] = sorted(
            name for name in names if not (directory_path / name).is_symlink()
        )
        for filename in sorted(filenames):
            path = directory_path / filename
            if path.is_symlink() or not path.is_file():
                continue
            entries.append(
                EvidenceEntry(
                    path=path.relative_to(resolved).as_posix(),
                    size=path.stat().st_size,
                    sha256=_file_digest(path),
                )
            )
    return tuple(sorted(entries, key=lambda entry: entry.path))


def manifest_text(entries: tuple[EvidenceEntry, ...]) -> str:
    """Return one JSON Lines text for the evidence index entries."""
    return "".join(
        json.dumps(
            {"path": entry.path, "sha256": entry.sha256, "size": entry.size},
            sort_keys=True,
        )
        + "\n"
        for entry in entries
    )
