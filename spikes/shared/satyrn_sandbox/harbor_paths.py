"""Map Harbor's structured container paths to declared host directories."""

from pathlib import Path, PurePath, PurePosixPath


def map_harbor_path(
    value: str | PurePath,
    *,
    workspace: Path,
    tests_root: Path,
    logs_root: Path,
) -> Path:
    path = PurePosixPath(str(value))
    if path.is_absolute():
        for root, target in (
            (PurePosixPath("/app"), workspace),
            (PurePosixPath("/tests"), tests_root),
            (PurePosixPath("/logs"), logs_root),
        ):
            if path == root:
                return target
            if root in path.parents:
                from satyrn_sandbox.transfer import resolve_declared_path

                return resolve_declared_path(
                    target, PurePath(*path.relative_to(root).parts)
                )
        raise ValueError(f"Path is outside declared roots: {value}")
    from satyrn_sandbox.transfer import resolve_declared_path

    return resolve_declared_path(workspace, PurePath(*path.parts))
