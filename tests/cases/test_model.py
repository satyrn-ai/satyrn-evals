"""Prove that the committed case schema agrees with the model that owns it."""

from __future__ import annotations

from pathlib import Path
from typing import cast

from satyrn_evals.cases.model import CaseSpec
from satyrn_evals.runtime.json import JsonValue, read_json
from tests.support import as_object

SCHEMA_PATH: Path = (
    Path(__file__).parents[2] / "src" / "satyrn_evals" / "cases" / "case.schema.json"
)


def test_generated_schema_matches_the_committed_case_schema() -> None:
    """The committed file cannot drift from the case model."""
    # CaseSpec.model_json_schema returns dict[str, Any]. This cast is the one
    # place where untyped data enters this test, and it is the reason that
    # rule 2 allows. read_json already returns JsonValue.
    generated = cast("dict[str, JsonValue]", CaseSpec.model_json_schema())
    committed = as_object(read_json(SCHEMA_PATH))
    assert generated == committed
