"""Prove that the case model keeps its committed schema and its path rule."""

from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest
from pydantic import TypeAdapter, ValidationError

from satyrn_evals.cases.model import CaseSpec, RelativePosixPath
from satyrn_evals.runtime.json import JsonValue, read_json
from tests.support import as_object

SCHEMA_PATH: Path = (
    Path(__file__).parents[2] / "src" / "satyrn_evals" / "cases" / "case.schema.json"
)

PATH_ADAPTER: TypeAdapter[str] = TypeAdapter(RelativePosixPath)

ACCEPTED_PATHS: tuple[str, ...] = (
    "case.yaml",
    "workspace/readme.md",
    "grader/test_home.py",
    ".hidden/file",
    "a.b/c",
)

REJECTED_PATHS: tuple[str, ...] = (
    "",
    "/absolute/path",
    "../escape",
    "./workspace",
    "a/../b",
    "a/./b",
    "a//b",
    "a/",
    "a\\b",
    "ok\n../x",
    "..\n/x",
    "ok\nnot/a/path",
    "ok\r../x",
)


def test_generated_schema_matches_the_committed_case_schema() -> None:
    """The committed file cannot drift from the case model."""
    # CaseSpec.model_json_schema returns dict[str, Any]. This cast is the one
    # place where untyped data enters this test, and it is the reason that
    # rule 2 allows. read_json already returns JsonValue.
    generated = cast("dict[str, JsonValue]", CaseSpec.model_json_schema())
    committed = as_object(read_json(SCHEMA_PATH))
    assert generated == committed


@pytest.mark.parametrize("path", ACCEPTED_PATHS)
def test_relative_posix_path_accepts_a_path_inside_a_case(path: str) -> None:
    assert PATH_ADAPTER.validate_python(path) == path


@pytest.mark.parametrize("path", REJECTED_PATHS)
def test_relative_posix_path_rejects_a_path_that_leaves_the_case(path: str) -> None:
    with pytest.raises(ValidationError):
        PATH_ADAPTER.validate_python(path)
