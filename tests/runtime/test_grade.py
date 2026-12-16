"""Tests for the typed grading rules: check results and workspace layout."""

from __future__ import annotations

from pathlib import Path

from satyrn_evals.runtime.grade import (
    CheckResult,
    Layout,
    build_check_results,
    layout_report,
    pristine_map,
)


def test_missing_expected_id_is_a_failed_check() -> None:
    results = build_check_results(("first", "missing"), {"first": 0})

    assert results == (
        CheckResult(id="first", status="passed", exit_code=0),
        CheckResult(id="missing", status="failed", exit_code=None),
    )


def test_layout_report_separates_path_violations_from_test_results(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    (workspace / "templates").mkdir(parents=True)
    (workspace / "templates" / "home.html").write_text("pristine")
    pristine = pristine_map(workspace)

    (workspace / "templates" / "home.html").write_text("allowed")
    (workspace / "notes.txt").write_text("outside")
    (workspace / "__pycache__").mkdir()
    (workspace / "__pycache__" / "ignored.pyc").write_bytes(b"ignored")

    report = layout_report(
        workspace,
        pristine,
        Layout(allow=("templates/**", "specs/**"), ignore=("__pycache__/**",)),
    )

    assert report.out_of_layout == ("notes.txt",)
    assert "__pycache__/ignored.pyc" not in report.created
    assert build_check_results(("check",), {"check": 0})[0].status == "passed"


def test_layout_report_keeps_legal_posix_names_with_backslash_and_newline(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "base.txt").write_text("pristine")
    pristine = pristine_map(workspace)
    backslash = "back\\slash.html"
    newline = "line\nbreak.html"
    (workspace / backslash).write_text("created")
    (workspace / newline).write_text("created")

    report = layout_report(workspace, pristine, Layout(allow=("**",), ignore=()))

    assert set(report.created) == {backslash, newline}


def test_layout_report_skips_an_agent_created_symlink(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "base.txt").write_text("pristine")
    pristine = pristine_map(workspace)
    host_file = tmp_path / "host-secret.txt"
    host_file.write_text("host secret")
    (workspace / "leak.txt").symlink_to(host_file)

    report = layout_report(workspace, pristine, Layout(allow=("**",), ignore=()))

    assert "leak.txt" not in report.created
    assert "leak.txt" not in report.modified
    assert "leak.txt" not in report.out_of_layout


def test_layout_report_names_a_deleted_path_as_outside_the_layout(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    (workspace / "specs").mkdir(parents=True)
    (workspace / "specs" / "mission.md").write_text("mission")
    (workspace / "app.py").write_text("app")
    (workspace / "__pycache__").mkdir()
    (workspace / "__pycache__" / "cached.pyc").write_bytes(b"cached")
    pristine = pristine_map(workspace)

    (workspace / "app.py").unlink()
    (workspace / "specs" / "mission.md").unlink()
    (workspace / "__pycache__" / "cached.pyc").unlink()
    (workspace / "notes.txt").write_text("outside")
    (workspace / "templates").mkdir()
    (workspace / "templates" / "home.html").write_text("home")

    report = layout_report(
        workspace,
        pristine,
        Layout(
            allow=("app.py", "specs/**", "templates/**"),
            ignore=("__pycache__/**",),
        ),
    )

    assert report.created == ("notes.txt", "templates/home.html")
    assert report.modified == ()
    assert report.out_of_layout == ("app.py", "notes.txt", "specs/mission.md")
    assert "__pycache__/cached.pyc" not in report.out_of_layout
