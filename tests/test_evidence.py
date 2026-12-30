"""Prove the raw evidence index format, skip rules, and path guards."""

from __future__ import annotations

import hashlib
import json
import os
import socket
from pathlib import Path

import pytest

from satyrn_evals.cli import main
from satyrn_evals.runtime.evidence import (
    index_evidence,
    manifest_text,
    write_evidence_index,
)


def test_index_lists_regular_files_sorted_with_exact_hashes(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    (root / "nested").mkdir(parents=True)
    payloads = {
        "Z.txt": b"upper\n",
        "b.txt": b"second\n",
        "a.txt": b"",
        "nested/c.txt": b"third\n",
        "nested/a.txt": b"deep first\n",
    }
    for relative in ("b.txt", "nested/c.txt", "Z.txt", "a.txt", "nested/a.txt"):
        (root / relative).write_bytes(payloads[relative])

    entries = index_evidence(root)

    assert [entry.path for entry in entries] == [
        "Z.txt",
        "a.txt",
        "b.txt",
        "nested/a.txt",
        "nested/c.txt",
    ]
    for entry in entries:
        data = payloads[entry.path]
        assert entry.size == len(data)
        assert entry.sha256 == hashlib.sha256(data).hexdigest()

    lines = manifest_text(entries).splitlines()
    assert len(lines) == len(payloads)
    for line, expected_path in zip(
        lines,
        ["Z.txt", "a.txt", "b.txt", "nested/a.txt", "nested/c.txt"],
        strict=True,
    ):
        record = json.loads(line)
        assert record == {
            "path": expected_path,
            "sha256": hashlib.sha256(payloads[expected_path]).hexdigest(),
            "size": len(payloads[expected_path]),
        }


def test_index_skips_symlinks_to_inside_outside_and_broken_targets(
    tmp_path: Path,
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    external_secret = outside / "secret.txt"
    external_secret.write_bytes(b"external secret\n")

    root = tmp_path / "evidence"
    (root / "sub").mkdir(parents=True)
    (root / "real.txt").write_bytes(b"real\n")
    (root / "sub" / "inner.txt").write_bytes(b"inner\n")

    (root / "link-external.txt").symlink_to(external_secret)
    (root / "link-internal.txt").symlink_to(root / "real.txt")
    (root / "broken.txt").symlink_to(root / "absent.txt")
    (root / "linked-outside-dir").symlink_to(outside, target_is_directory=True)
    (root / "linked-inside-dir").symlink_to(root / "sub", target_is_directory=True)
    (root / "loop").symlink_to(root, target_is_directory=True)

    entries = index_evidence(root)

    assert [entry.path for entry in entries] == ["real.txt", "sub/inner.txt"]
    secret_digest = hashlib.sha256(b"external secret\n").hexdigest()
    assert all(entry.sha256 != secret_digest for entry in entries)


def test_index_skips_special_files_and_directories_without_blocking(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "evidence"
    (root / "empty-dir").mkdir(parents=True)
    (root / "real.txt").write_bytes(b"data")
    fifo = root / "pipe.fifo"
    os.mkfifo(fifo)
    monkeypatch.chdir(root)
    server = socket.socket(socket.AF_UNIX)
    try:
        server.bind("ipc.sock")
        assert (root / "ipc.sock").exists()
        entries = index_evidence(root)
    finally:
        server.close()

    assert [entry.path for entry in entries] == ["real.txt"]


def test_index_refuses_missing_and_non_directory_roots(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not a directory"):
        index_evidence(tmp_path / "missing")

    plain_file = tmp_path / "plain.txt"
    plain_file.write_bytes(b"not a dir\n")
    with pytest.raises(ValueError, match="not a directory"):
        index_evidence(plain_file)


def test_cli_evidence_index_refuses_invalid_roots_without_traceback(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    plain_file = tmp_path / "plain.txt"
    plain_file.write_bytes(b"not a dir\n")

    for bad_root in (tmp_path / "missing", plain_file):
        assert main(["evidence-index", "--root", str(bad_root)]) == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "not a directory" in captured.err
        assert captured.err.startswith("satyrn-evals:")
        assert "Traceback" not in captured.err


def test_cli_evidence_index_stdout_and_output_file_are_deterministic(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    (root / "one.txt").write_text("hello\n")
    (root / "two.txt").write_bytes(b"world\n")

    assert main(["evidence-index", "--root", str(root)]) == 0
    first_stdout = capsys.readouterr().out
    assert [json.loads(line)["path"] for line in first_stdout.splitlines()] == [
        "one.txt",
        "two.txt",
    ]

    output = tmp_path / "out" / "evidence-index.jsonl"
    assert main(["evidence-index", "--root", str(root), "--output", str(output)]) == 0
    summary = json.loads(capsys.readouterr().out.strip())
    assert summary == {"evidence_index": str(output.resolve()), "files": 2}
    first_file_bytes = output.read_bytes()
    assert first_file_bytes.decode("utf-8") == first_stdout

    assert main(["evidence-index", "--root", str(root), "--output", str(output)]) == 0
    capsys.readouterr()
    assert output.read_bytes() == first_file_bytes


def test_write_evidence_index_owns_path_rules_and_write(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    (root / "one.txt").write_bytes(b"hello\n")
    (root / "two.txt").write_bytes(b"world\n")

    output = tmp_path / "nested-out" / "index.jsonl"
    count = write_evidence_index(root, output)

    assert count == 2
    assert output.read_text(encoding="utf-8") == manifest_text(index_evidence(root))

    existing = root / "existing.jsonl"
    existing.write_bytes(b"untouched\n")
    with pytest.raises(ValueError, match="must not be inside the indexed root"):
        write_evidence_index(root, existing)
    assert existing.read_bytes() == b"untouched\n"

    with pytest.raises(ValueError, match="not a directory"):
        write_evidence_index(tmp_path / "missing", tmp_path / "never.jsonl")
    assert not (tmp_path / "never.jsonl").exists()


def test_index_and_cli_fail_on_unreadable_subdirectory(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    if os.geteuid() == 0:
        pytest.skip("the root user can read mode-000 directories")
    root = tmp_path / "evidence"
    locked = root / "locked"
    locked.mkdir(parents=True)
    (root / "top.txt").write_bytes(b"top\n")
    (locked / "inside.txt").write_bytes(b"inside\n")
    output = tmp_path / "index.jsonl"

    locked.chmod(0o000)
    try:
        with pytest.raises(PermissionError):
            index_evidence(root)
        exit_code = main(
            ["evidence-index", "--root", str(root), "--output", str(output)]
        )
    finally:
        locked.chmod(0o755)

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("satyrn-evals:")
    assert "Traceback" not in captured.err
    assert not output.exists()


def test_cli_evidence_index_refuses_output_inside_root_without_writing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    (root / "one.txt").write_text("hello\n")

    fresh_output = root / "manifest.jsonl"
    assert (
        main(["evidence-index", "--root", str(root), "--output", str(fresh_output)])
        == 1
    )
    assert "must not be inside the indexed root" in capsys.readouterr().err
    assert not fresh_output.exists()

    existing_output = root / "existing.jsonl"
    existing_output.write_bytes(b"keep me\n")
    assert (
        main(["evidence-index", "--root", str(root), "--output", str(existing_output)])
        == 1
    )
    capsys.readouterr()
    assert existing_output.read_bytes() == b"keep me\n"

    symlink_to_inside = tmp_path / "alias.jsonl"
    symlink_to_inside.symlink_to(root / "target.jsonl")
    assert (
        main(
            [
                "evidence-index",
                "--root",
                str(root),
                "--output",
                str(symlink_to_inside),
            ]
        )
        == 1
    )
    capsys.readouterr()
    assert not (root / "target.jsonl").exists()

    subdir_link = tmp_path / "subdir-alias"
    subdir_link.symlink_to(root, target_is_directory=True)
    assert (
        main(
            [
                "evidence-index",
                "--root",
                str(root),
                "--output",
                str(subdir_link / "via-link.jsonl"),
            ]
        )
        == 1
    )
    capsys.readouterr()
    assert not (root / "via-link.jsonl").exists()
