"""Copy declared trial files without following links or special files."""

from __future__ import annotations

import contextlib
import os
import stat
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path, PurePath


def resolve_declared_path(root: Path, relative: PurePath) -> Path:
    """Resolve one lexical path below a declared root."""
    if relative.is_absolute():
        raise ValueError(f"absolute artifact paths are not allowed: {relative}")
    if ".." in relative.parts:
        raise ValueError(f"parent traversal is not allowed: {relative}")
    return root.joinpath(relative)


def _open_directory(path: Path, *, create: bool = False) -> int:
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        if not create:
            raise
        path.mkdir(parents=True, exist_ok=False)
        info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode):
        raise ValueError(f"symbolic link not allowed: {path}")
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"directory required: {path}")
    try:
        return os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as error:
        raise ValueError(f"symbolic link not allowed: {path}") from error


def _open_child_directory(parent: int, name: str, path: Path, *, create: bool) -> int:
    try:
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        if not create:
            raise
        os.mkdir(name, dir_fd=parent)
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if stat.S_ISLNK(info.st_mode):
        raise ValueError(f"symbolic link not allowed: {path}")
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"directory required: {path}")
    try:
        return os.open(
            name,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
            dir_fd=parent,
        )
    except OSError as error:
        raise ValueError(f"symbolic link not allowed: {path}") from error


def _copy_open_file(source_fd: int, destination_fd: int) -> None:
    with (
        os.fdopen(source_fd, "rb", closefd=True) as source,
        os.fdopen(destination_fd, "wb", closefd=True) as destination,
    ):
        while chunk := source.read(1024 * 1024):
            destination.write(chunk)


def _copy_file_at(  # noqa: PLR0913, PLR0917 - one copy names both directory handles
    source_parent: int,
    destination_parent: int,
    name: str,
    source_path: Path,
    destination_path: Path,
    info: os.stat_result,
) -> None:
    try:
        source_fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=source_parent)
    except OSError as error:
        raise ValueError(f"symbolic link not allowed: {source_path}") from error
    try:
        try:
            destination_fd = os.open(
                name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                stat.S_IMODE(info.st_mode),
                dir_fd=destination_parent,
            )
        except OSError as error:
            raise ValueError(f"unsafe destination file: {destination_path}") from error
        _copy_open_file(source_fd, destination_fd)
    except Exception:
        with contextlib.suppress(OSError):
            os.close(source_fd)
        raise


def _copy_directory(
    source_fd: int, destination_fd: int, source: Path, destination: Path
) -> None:
    with os.scandir(source_fd) as entries:
        ordered = sorted(entries, key=lambda entry: entry.name)
    for entry in ordered:
        source_path = source / entry.name
        destination_path = destination / entry.name
        info = entry.stat(follow_symlinks=False)
        if stat.S_ISLNK(info.st_mode):
            raise ValueError(f"symbolic link not allowed: {source_path}")
        if stat.S_ISDIR(info.st_mode):
            child_source = _open_child_directory(
                source_fd, entry.name, source_path, create=False
            )
            try:
                child_destination = _open_child_directory(
                    destination_fd, entry.name, destination_path, create=True
                )
                try:
                    _copy_directory(
                        child_source,
                        child_destination,
                        source_path,
                        destination_path,
                    )
                finally:
                    os.close(child_destination)
            finally:
                os.close(child_source)
        elif stat.S_ISREG(info.st_mode):
            _copy_file_at(
                source_fd,
                destination_fd,
                entry.name,
                source_path,
                destination_path,
                info,
            )
        else:
            raise ValueError(f"special file not allowed: {source_path}")


def ensure_declared_directory(destination: Path) -> None:
    """Create a destination directory without accepting a link or other file."""
    destination_fd = _open_directory(destination, create=True)
    os.close(destination_fd)


def copy_declared_tree(source: Path, destination: Path) -> None:
    """Copy a tree while rejecting links and special files below each root."""
    source_fd = _open_directory(source)
    try:
        destination_fd = _open_directory(destination, create=True)
        try:
            _copy_directory(source_fd, destination_fd, source, destination)
        finally:
            os.close(destination_fd)
    finally:
        os.close(source_fd)


def _resolve_inside_root(source: Path) -> Path:
    """Return the link target when it stays inside the source's own tree."""
    if not source.is_symlink():
        return source
    target = source.resolve()
    try:
        target.relative_to(source.parent.resolve())
    except ValueError:
        raise ValueError(f"symbolic link escapes its directory: {source}") from None
    if not target.is_file():
        raise ValueError(f"symbolic link target is not a file: {source}")
    return target


def _copy_regular_file(source_fd: int, source: Path, destination: Path) -> None:
    """Copy one open regular file into a new destination file."""
    info = os.fstat(source_fd)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"special file not allowed: {source}")
    destination_parent = _open_directory(destination.parent, create=True)
    try:
        destination_fd = os.open(
            destination.name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            stat.S_IMODE(info.st_mode),
            dir_fd=destination_parent,
        )
        _copy_open_file(source_fd, destination_fd)
    finally:
        os.close(destination_parent)


def copy_declared_file(source: Path, destination: Path) -> None:
    """Copy one regular file and never replace an existing destination."""
    # Agents create links inside their own workspace, for example to a shared
    # cache. Follow a link only when its target stays inside the workspace;
    # a link that escapes the tree is still refused.
    source = _resolve_inside_root(source)
    try:
        source_fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as error:
        raise ValueError(f"symbolic link not allowed: {source}") from error
    try:
        _copy_regular_file(source_fd, source, destination)
    except Exception:
        with contextlib.suppress(OSError):
            os.close(source_fd)
        raise


def snapshot_agent_workspace(workspace: Path, verifier_workspace: Path) -> None:
    """Create a fresh verifier snapshot without changing the agent workspace."""
    if verifier_workspace.exists() or verifier_workspace.is_symlink():
        raise FileExistsError(verifier_workspace)
    copy_declared_tree(workspace, verifier_workspace)
