"""Prove that the case model keeps its committed schema and its path rule."""

from __future__ import annotations

import re
from pathlib import Path
from typing import cast

import pytest
from jsonschema import Draft202012Validator
from jsonschema import ValidationError as SchemaError
from pydantic import TypeAdapter, ValidationError

from satyrn_evals.cases.model import (
    CaseSpec,
    ExpectedOutput,
    Metadata,
    RelativePosixPath,
)
from satyrn_evals.runtime.json import JsonValue, read_json
from tests.support import as_object

SCHEMA_PATH: Path = (
    Path(__file__).parents[2] / "src" / "satyrn_evals" / "cases" / "case.schema.json"
)

PATH_ADAPTER: TypeAdapter[str] = TypeAdapter(RelativePosixPath)

CASE_SCHEMA: dict[str, JsonValue] = as_object(read_json(SCHEMA_PATH))
Draft202012Validator.check_schema(CASE_SCHEMA)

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


def _case_document(inputs: dict[str, JsonValue]) -> dict[str, JsonValue]:
    """Return one complete case document with the given inputs block."""
    check = "grader_tests/test_home.py::test_home_has_html5_doctype"
    return {
        "id": "alpha",
        "title": "The alpha case",
        "inputs": inputs,
        "interface": {"command": ["{python}", "-m", "app", "{port}"]},
        "sandbox": {
            "hardware": "local-gpu",
            "network": "loopback-only",
            "artifacts": ["workspace"],
            "toolchains": ["pi"],
        },
        "expected_output": {"checks": [check], "known_broken_check": check},
        "metadata": {"tags": ["web"], "source": "provenance.json"},
    }


def _validate_document(document: dict[str, JsonValue]) -> None:
    """Refuse a case document that the committed schema rejects."""
    # The jsonschema stub types validate() with an untyped record.
    Draft202012Validator(CASE_SCHEMA).validate(document)  # pyright: ignore[reportUnknownMemberType]


def test_the_interface_accepts_an_optional_application_probe() -> None:
    document = _case_document(
        {"instruction": "instruction.md", "workspace": "workspace"}
    )
    as_object(document["interface"])["probe"] = "application_probe.py"

    spec = CaseSpec.model_validate(document)

    assert spec.interface.probe == "application_probe.py"


@pytest.mark.parametrize("path", ["/absolute/application_probe.py", "../escape"])
def test_the_interface_rejects_a_probe_path_outside_the_case(path: str) -> None:
    document = _case_document(
        {"instruction": "instruction.md", "workspace": "workspace"}
    )
    as_object(document["interface"])["probe"] = path

    with pytest.raises(ValueError, match=re.escape(path)):
        CaseSpec.model_validate(document)


def test_the_case_schema_accepts_each_one_prompt_source_form() -> None:
    instruction: dict[str, JsonValue] = {
        "instruction": "instruction.md",
        "workspace": "workspace",
    }
    prompts: dict[str, JsonValue] = {
        "prompts": "prompts",
        "workspace": "workspace",
    }
    for inputs in (instruction, prompts):
        _validate_document(_case_document(inputs))


@pytest.mark.parametrize(
    ("command", "message"),
    [
        ((), "must not be empty"),
        (("{python}", "", "{port}"), "empty token"),
        (("{python}", "-m", "app"), "placeholder"),
    ],
    ids=["no command", "empty token", "no port placeholder"],
)
def test_the_interface_rejects_an_incomplete_command(
    command: tuple[str, ...], message: str
) -> None:
    """The model refuses an interface that no application can start.

    The committed schema states the shape of the command, and the model also
    rejects an empty list, an empty token, and a command without `{port}`.
    """
    document = _case_document(
        {"instruction": "instruction.md", "workspace": "workspace"}
    )
    document["interface"] = {"command": list(command)}
    with pytest.raises(ValidationError, match=message):
        CaseSpec.model_validate(document)


def test_the_case_schema_rejects_no_prompt_source_or_both() -> None:
    neither: dict[str, JsonValue] = {"workspace": "workspace"}
    both: dict[str, JsonValue] = {
        "instruction": "instruction.md",
        "prompts": "prompts",
        "workspace": "workspace",
    }
    for inputs in (neither, both):
        with pytest.raises(SchemaError):
            _validate_document(_case_document(inputs))


def test_metadata_rejects_a_model_field() -> None:
    with pytest.raises(ValidationError, match="model"):
        Metadata.model_validate(
            {"tags": ["web"], "source": "provenance.json", "model": "qwen"}
        )


def test_metadata_requires_tags_and_source() -> None:
    for missing in ("tags", "source"):
        fields = {"tags": ["web"], "source": "provenance.json"}
        del fields[missing]
        with pytest.raises(ValidationError, match=missing):
            Metadata.model_validate(fields)


def test_metadata_accepts_local_gpu_hardware() -> None:
    inputs: dict[str, JsonValue] = {
        "instruction": "instruction.md",
        "workspace": "workspace",
    }
    spec = CaseSpec.model_validate(_case_document(inputs))
    assert spec.sandbox.hardware == "local-gpu"
    assert spec.metadata.tags == ("web",)


def test_expected_output_rejects_a_known_broken_check_not_in_checks() -> None:
    with pytest.raises(ValidationError, match="known_broken_check"):
        ExpectedOutput(
            checks=("grader_tests/test_home.py::test_home_has_html5_doctype",),
            known_broken_check="grader_tests/test_home.py::test_other",
        )


@pytest.mark.parametrize("path", ACCEPTED_PATHS)
def test_relative_posix_path_accepts_a_path_inside_a_case(path: str) -> None:
    assert PATH_ADAPTER.validate_python(path) == path


@pytest.mark.parametrize("path", REJECTED_PATHS)
def test_relative_posix_path_rejects_a_path_that_leaves_the_case(path: str) -> None:
    with pytest.raises(ValidationError):
        PATH_ADAPTER.validate_python(path)
