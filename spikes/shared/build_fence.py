#!/usr/bin/env python3
"""Build the pinned Fence source with the recorded Satyrn compatibility patches."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(source: dict, destination: Path) -> None:
    with urllib.request.urlopen(source["source_tarball"], timeout=60) as response:
        destination.write_bytes(response.read())
    actual = digest(destination)
    if actual != source["source_tarball_sha256"]:
        raise RuntimeError(f"Fence source tarball digest mismatch: {actual}")


def apply_patches(source: dict, source_root: Path) -> None:
    for record in source.get("patches", []):
        patch_path = ROOT / record["path"]
        actual = digest(patch_path)
        if actual != record["sha256"]:
            raise RuntimeError(f"Fence patch digest mismatch: {patch_path}")
        subprocess.run(
            ["patch", "-p1", "--input", str(patch_path)],
            cwd=source_root,
            check=True,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".tools/bin/fence",
        help="Destination for the patched Fence executable",
    )
    arguments = parser.parse_args()
    source = json.loads((ROOT / "SOURCE.json").read_text())["fence"]
    go = shutil.which("go")
    patch = shutil.which("patch")
    if go is None or patch is None:
        raise RuntimeError("Go and patch are required to build Fence")
    version_output = subprocess.check_output([go, "version"], text=True)
    match = re.search(r"go([0-9.]+)", version_output)
    actual_go = match.group(1) if match else "unknown"
    if actual_go != source["go_version"]:
        raise RuntimeError(
            f"Go version mismatch: expected {source['go_version']}, got {actual_go}"
        )

    with tempfile.TemporaryDirectory(prefix="satyrn-fence-build-") as temporary:
        temporary_root = Path(temporary)
        archive = temporary_root / "fence.tar.gz"
        download(source, archive)
        with tarfile.open(archive, "r:gz") as bundle:
            bundle.extractall(temporary_root, filter="data")
        source_root = temporary_root / f"fence-{source['version']}"
        if not source_root.is_dir():
            raise RuntimeError(f"Missing Fence source directory: {source_root}")
        apply_patches(source, source_root)
        environment = os.environ.copy()
        environment["CGO_ENABLED"] = "0"
        output = temporary_root / "fence"
        subprocess.run(
            [
                go,
                "build",
                "-trimpath",
                "-ldflags",
                " ".join(source["build_ldflags"]),
                "-o",
                str(output),
                source["module"],
            ],
            cwd=source_root,
            env=environment,
            check=True,
        )
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(output, arguments.output)
        arguments.output.chmod(0o755)
    print(f"Built {arguments.output} with Go {actual_go}")


if __name__ == "__main__":
    main()
