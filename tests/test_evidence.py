"""Prove the raw evidence index manifest and its path rules."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from satyrn_evals.cli import main
from satyrn_evals.runtime.evidence import index_evidence, manifest_text


def test_index_lists_regular_files_sorted_with_hashes(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    (root / "nested").mkdir(parents=True)
    (root / "b.txt").write_bytes(b"second\n")
    (root / "a.txt").write_bytes(b"first\n")
    (root / "nested" / "c.txt").write_bytes(b"third\n")
    (root / "link.txt").symlink_to(root / "a.txt")
    (root / "linked-dir").symlink_to(root / "nested", target_is_directory=True)

    entries = index_evidence(root)

    assert [entry.path for entry in entries] == [
        "a.txt",
        "b.txt",
        "nested/c.txt",
    ]
    assert entries[0].size == 6
    assert entries[0].sha256 == hashlib.sha256(b"first\n").hexdigest()
    lines = manifest_text(entries).splitlines()
    assert [json.loads(line)["path"] for line in lines] == [
        "a.txt",
        "b.txt",
        "nested/c.txt",
    ]
    assert json.loads(lines[0])["size"] == 6


def test_index_refuses_a_missing_root(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not a directory"):
        index_evidence(tmp_path / "missing")


def test_cli_evidence_index_prints_stdout_and_writes_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    (root / "one.txt").write_text("hello\n")
    output = tmp_path / "manifest.jsonl"

    assert main(["evidence-index", "--root", str(root)]) == 0
    stdout_lines = capsys.readouterr().out.strip().splitlines()
    assert len(stdout_lines) == 1
    assert json.loads(stdout_lines[0])["path"] == "one.txt"

    assert main(["evidence-index", "--root", str(root), "--output", str(output)]) == 0
    summary = json.loads(capsys.readouterr().out.strip())
    assert summary["files"] == 1
    assert summary["evidence_index"] == str(output.resolve())
    assert json.loads(output.read_text().strip())["size"] == 6


def test_cli_evidence_index_refuses_output_inside_root(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    (root / "one.txt").write_text("hello\n")
    output = root / "manifest.jsonl"

    assert main(["evidence-index", "--root", str(root), "--output", str(output)]) == 1
    assert "must not be inside the indexed root" in capsys.readouterr().err
    assert not output.exists()
