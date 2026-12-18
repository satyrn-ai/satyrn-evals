from __future__ import annotations

import os
import socket
import tempfile
import unittest
from pathlib import Path, PurePath
from typing import override

from satyrn_evals.sandbox.transfer import (
    copy_declared_file,
    copy_declared_tree,
    resolve_declared_path,
    snapshot_agent_workspace,
)


class TransferTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        self.destination = self.root / "destination"
        self.source.mkdir()

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_resolve_rejects_parent_and_absolute_targets(self) -> None:
        with self.assertRaisesRegex(ValueError, "parent"):
            resolve_declared_path(self.root, PurePath("../outside"))
        with self.assertRaisesRegex(ValueError, "absolute"):
            resolve_declared_path(self.root, PurePath("/etc/passwd"))
        self.assertEqual(
            resolve_declared_path(self.root, PurePath("nested/file.txt")),
            self.root / "nested/file.txt",
        )

    def test_nested_tree_retains_paths_and_contents(self) -> None:
        (self.source / "nested").mkdir()
        (self.source / "nested/file.txt").write_text("expected")
        (self.source / "root.txt").write_text("root")
        copy_declared_tree(self.source, self.destination)
        self.assertEqual((self.destination / "nested/file.txt").read_text(), "expected")
        self.assertEqual((self.destination / "root.txt").read_text(), "root")

    def test_parent_directory_symlink_is_rejected(self) -> None:
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_text("secret")
        (self.source / "linked").symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symbolic link"):
            copy_declared_tree(self.source, self.destination)
        self.assertFalse((self.destination / "secret.txt").exists())

    def test_file_symlink_is_rejected(self) -> None:
        secret = self.root / "secret.txt"
        secret.write_text("secret")
        (self.source / "link.txt").symlink_to(secret)
        with self.assertRaisesRegex(ValueError, "symbolic link"):
            copy_declared_tree(self.source, self.destination)

    def test_fifo_is_rejected(self) -> None:
        os.mkfifo(self.source / "pipe")
        with self.assertRaisesRegex(ValueError, "special file"):
            copy_declared_tree(self.source, self.destination)

    def test_socket_is_rejected(self) -> None:
        with socket.socket(socket.AF_UNIX) as sock:
            sock.bind(str(self.source / "socket"))
            with self.assertRaisesRegex(ValueError, "special file"):
                copy_declared_tree(self.source, self.destination)

    def test_destination_directory_symlink_is_rejected(self) -> None:
        (self.source / "nested").mkdir()
        (self.source / "nested/file.txt").write_text("expected")
        outside = self.root / "outside"
        outside.mkdir()
        self.destination.mkdir()
        (self.destination / "nested").symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symbolic link"):
            copy_declared_tree(self.source, self.destination)
        self.assertFalse((outside / "file.txt").exists())

    def test_single_file_follows_inside_links_and_rejects_escaping_links(self) -> None:
        source = self.source / "file.txt"
        source.write_text("expected")
        source_link = self.source / "source-link.txt"
        source_link.symlink_to(source)
        copy_declared_file(source_link, self.destination / "linked.txt")
        self.assertEqual((self.destination / "linked.txt").read_text(), "expected")
        outside = self.root / "outside.txt"
        outside.write_text("secret")
        escaping_link = self.source / "escaping.txt"
        escaping_link.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "symbolic link"):
            copy_declared_file(escaping_link, self.destination / "escaped.txt")
        destination_link = self.root / "destination-link.txt"
        destination_link.symlink_to(self.root / "outside.txt")
        with self.assertRaises((ValueError, FileExistsError)):
            copy_declared_file(source, destination_link)
        copy_declared_file(source, self.destination / "copy.txt")
        self.assertEqual((self.destination / "copy.txt").read_text(), "expected")

    def test_verifier_snapshot_contains_no_hidden_symlink(self) -> None:
        (self.source / "app.py").write_text("print('ok')")
        hidden = self.root / "hidden.json"
        hidden.write_text("secret")
        (self.source / "grader-link").symlink_to(hidden)
        verifier = self.root / "verifier-workspace"
        with self.assertRaisesRegex(ValueError, "symbolic link"):
            snapshot_agent_workspace(self.source, verifier)
        self.assertFalse((verifier / "grader-link").exists())
        self.assertFalse((verifier / "hidden.json").exists())


if __name__ == "__main__":
    unittest.main()
