"""Exercise the runtime Phase 2 model and seed grading contracts."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.cases.agentclinic_phase2_fixtures import (
    BASE_MODEL_MODELS,
    EXTRA_REQUIRED_ARGUMENT_MODELS,
    FIXED_TIMESTAMP_MODELS,
    KEYWORD_SEEDS_MODELS,
    KW_ONLY_MODELS,
    MISSING_SCOPE_MODELS,
    MODULE_QUALIFIED_MODELS,
    NAIVE_POST_INIT_MODELS,
    PERMITTED_PYDANTIC_MODELS,
    PLAIN_CLASS_MODELS,
    POSITIONAL_ONLY_MODELS,
    POST_INIT_TIMEZONE_MODELS,
    SHARED_TIMESTAMP_MODELS,
    SPELLING_ONLY_TIMEZONE_MODELS,
    TWO_SEEDS_MODELS,
)
from tests.cases.agentclinic_phase2_helpers import (
    CARD_COUNT_CHECK,
    CARD_DETAIL_CHECK,
    POSITIONAL_CHECK,
    SCOPE_CHECK,
    SEED_COUNT_CHECK,
    TIMEZONE_CHECK,
    _baseline_files,
    _build_case_python,
    _good,
    _grader_failures,
    _grader_outcome,
    _loaded,
    _models,
)

NULL_UTC_OFFSET_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, tzinfo


class NullUtcOffset(tzinfo):
    def utcoffset(self, dt):
        return None

    def dst(self, dt):
        return None


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(
        default_factory=lambda: datetime.now().replace(tzinfo=NullUtcOffset())
    )


complaints = [
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""
"""A timestamp whose non-null timezone supplies a null UTC offset."""

MISSING_TIMESTAMP_MODELS: str = """\
from datetime import datetime, timezone


class Complaint:
    def __init__(self, agent_name, text):
        self.agent_name = agent_name
        self.text = text


complaints = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
]
for complaint in complaints:
    complaint.timestamp = datetime.now(timezone.utc)
"""
"""Probe constructions lack timestamps, but the seeded board remains readable."""

PROBE_DEPENDENT_CHECKS: tuple[str, ...] = (
    CARD_COUNT_CHECK,
    CARD_DETAIL_CHECK,
    POSITIONAL_CHECK,
    TIMEZONE_CHECK,
    SEED_COUNT_CHECK,
    SCOPE_CHECK,
)

MALFORMED_PROBE: str = """\
import os
from pathlib import Path

Path(os.environ["SATYRN_PROBE_RESULT"]).write_text("{not-json", encoding="utf-8")
"""


def _probe_with_seed_group(group: object) -> str:
    """Return a probe that writes one supplied seed observation group."""
    observations = [
        {
            "object_id": 1,
            "error": None,
            "agent_name_type": "str",
            "text_type": "str",
            "agent_name": "probe-first",
            "text": "First probe complaint.",
            "timestamp": {
                "errors": [],
                "module": "datetime",
                "type": "datetime",
                "utc_offset_seconds": 0,
                "iso": "2026-01-02T00:00:00+00:00",
            },
        },
        {
            "object_id": 2,
            "error": None,
            "agent_name_type": "str",
            "text_type": "str",
            "agent_name": "probe-second",
            "text": "Second probe complaint.",
            "timestamp": {
                "errors": [],
                "module": "datetime",
                "type": "datetime",
                "utc_offset_seconds": 0,
                "iso": "2026-01-02T00:00:01+00:00",
            },
        },
    ]
    result = {
        "schema_version": 1,
        "positional": {"error": None, "observations": observations},
        "timestamp": {"error": None, "observations": observations},
        "seeds": group,
    }
    return (
        "import json\n"
        "import os\n"
        "from pathlib import Path\n"
        f"result = {result!r}\n"
        'Path(os.environ["SATYRN_PROBE_RESULT"]).write_text(\n'
        '    json.dumps(result), encoding="utf-8"\n'
        ")\n"
    )


@pytest.fixture(scope="module")
def case_python(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the case interpreter without changing the suite environment."""
    return _build_case_python(tmp_path_factory)


@pytest.mark.parametrize(
    "probe_source",
    [
        pytest.param("", id="absent-result"),
        pytest.param(MALFORMED_PROBE, id="malformed-result"),
        pytest.param("import os\nos._exit(0)\n", id="early-exit"),
    ],
)
def test_phase2_grader_fails_dependent_checks_without_a_usable_probe_result(
    case_python: Path, tmp_path: Path, probe_source: str
) -> None:
    """Absent, malformed, and lost results fail checks, not collection."""
    outcome = _grader_outcome(
        tmp_path,
        case_python,
        _good(_loaded()),
        probe_source=probe_source,
    )

    assert set(PROBE_DEPENDENT_CHECKS) <= set(outcome.failures)
    for check in PROBE_DEPENDENT_CHECKS:
        assert "application probe" in outcome.messages[check].casefold()


@pytest.mark.parametrize(
    "seed_group",
    [
        pytest.param({"error": None, "items": []}, id="missing-list-and-length"),
        pytest.param(
            {"error": None, "is_list": "yes", "length": 0, "items": []},
            id="invalid-is-list",
        ),
        pytest.param(
            {"error": None, "is_list": True, "length": "0", "items": []},
            id="invalid-length",
        ),
        pytest.param(
            {"error": None, "is_list": True, "length": True, "items": [{}]},
            id="boolean-length",
        ),
        pytest.param(
            {"error": None, "is_list": True, "length": 0, "items": {}},
            id="invalid-items",
        ),
        pytest.param(
            {"error": None, "is_list": True, "length": 1, "items": []},
            id="length-disagrees-with-items",
        ),
    ],
)
def test_phase2_grader_rejects_an_incomplete_seed_group(
    case_python: Path, tmp_path: Path, seed_group: object
) -> None:
    """Malformed seed observations fail every dependent check."""
    outcome = _grader_outcome(
        tmp_path,
        case_python,
        _good(_loaded()),
        probe_source=_probe_with_seed_group(seed_group),
    )

    assert set(outcome.failures) == set(PROBE_DEPENDENT_CHECKS)
    for check in PROBE_DEPENDENT_CHECKS:
        assert "application probe" in outcome.messages[check].casefold()


def test_phase2_grader_preserves_unreadable_seed_attribution(
    case_python: Path, tmp_path: Path
) -> None:
    """A complete group with an unreadable item fails only the seed count."""
    case = _loaded()
    probe = case.spec.interface.probe
    assert probe is not None
    probe_source = (case.grader / probe).read_text(encoding="utf-8")
    probe_source += """\
result_path = Path(os.environ["SATYRN_PROBE_RESULT"])
result = json.loads(result_path.read_text(encoding="utf-8"))
result["seeds"]["items"][0] = {
    "error": {"type": "RuntimeError", "message": "unreadable seed"}
}
result_path.write_text(json.dumps(result), encoding="utf-8")
"""
    outcome = _grader_outcome(
        tmp_path,
        case_python,
        _good(case),
        probe_source=probe_source,
    )

    assert outcome.failures == (SEED_COUNT_CHECK,)


def test_phase2_grader_rejects_a_non_null_tzinfo_with_a_null_utc_offset(
    case_python: Path, tmp_path: Path
) -> None:
    """A non-null timezone object must supply a non-null UTC offset."""
    files = _models(_good(_loaded()), NULL_UTC_OFFSET_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (TIMEZONE_CHECK,)


def test_phase2_grader_accepts_the_known_good_baseline(
    case_python: Path, tmp_path: Path
) -> None:
    """The runtime grader passes the original known-good files."""
    failures = _grader_failures(tmp_path, case_python, _good(_loaded()))
    assert failures == ()


def test_phase2_grader_fails_only_the_timezone_check_on_known_broken(
    case_python: Path, tmp_path: Path
) -> None:
    """The original known-broken baseline has one naive timestamp error."""
    case = _loaded()
    files = _baseline_files(case, case.known_broken)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (TIMEZONE_CHECK,)


def test_phase2_grader_accepts_d52c72_post_init_timezone(
    case_python: Path, tmp_path: Path
) -> None:
    """The valid d52c72 post-init timestamp must not fail the timezone check."""
    d52c72_files = _models(_good(_loaded()), POST_INIT_TIMEZONE_MODELS)
    assert _grader_failures(tmp_path, case_python, d52c72_files) == ()


def test_phase2_grader_accepts_keyword_seeds_and_list_appends(
    case_python: Path, tmp_path: Path
) -> None:
    """Keyword seeds and a list append create valid module-level seeds."""
    files = _models(_good(_loaded()), KEYWORD_SEEDS_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_accepts_module_qualified_dataclasses(
    case_python: Path, tmp_path: Path
) -> None:
    """Module-qualified dataclass and field names satisfy the model contract."""
    files = _models(_good(_loaded()), MODULE_QUALIFIED_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_accepts_a_plain_class(case_python: Path, tmp_path: Path) -> None:
    """A plain class can supply positional construction and aware timestamps."""
    files = _models(_good(_loaded()), PLAIN_CLASS_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_accepts_positional_only_construction(
    case_python: Path, tmp_path: Path
) -> None:
    """A positional-only constructor can supply aware default timestamps."""
    files = _models(_good(_loaded()), POSITIONAL_ONLY_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_preserves_positional_observations_without_a_timestamp(
    case_python: Path, tmp_path: Path
) -> None:
    """A missing timestamp fails only its own check, not positional construction."""
    files = _models(_good(_loaded()), MISSING_TIMESTAMP_MODELS)

    assert _grader_failures(tmp_path, case_python, files) == (TIMEZONE_CHECK,)


def test_phase2_grader_accepts_a_permitted_pydantic_model(
    case_python: Path, tmp_path: Path
) -> None:
    """A Pydantic model can meet the positional and timestamp contract."""
    files = _models(_good(_loaded()), PERMITTED_PYDANTIC_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_rejects_kw_only_dataclass_construction(
    case_python: Path, tmp_path: Path
) -> None:
    """A keyword-only constructor fails the required positional check."""
    kw_only_files = _models(_good(_loaded()), KW_ONLY_MODELS)
    failures = _grader_failures(tmp_path, case_python, kw_only_files)
    assert failures == (POSITIONAL_CHECK,)


def test_phase2_grader_rejects_an_extra_required_argument(
    case_python: Path, tmp_path: Path
) -> None:
    """A third required argument breaks two-value positional construction."""
    files = _models(_good(_loaded()), EXTRA_REQUIRED_ARGUMENT_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert POSITIONAL_CHECK in failures
    assert set(failures) <= {POSITIONAL_CHECK, TIMEZONE_CHECK}


def test_phase2_grader_rejects_a_fixed_timestamp(
    case_python: Path, tmp_path: Path
) -> None:
    """One fixed timestamp shared by all seeds fails the timestamp check."""
    files = _models(_good(_loaded()), FIXED_TIMESTAMP_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (TIMEZONE_CHECK,)


def test_phase2_grader_rejects_a_shared_timestamp_factory(
    case_python: Path, tmp_path: Path
) -> None:
    """A factory that returns one shared timestamp fails the timestamp check."""
    files = _models(_good(_loaded()), SHARED_TIMESTAMP_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (TIMEZONE_CHECK,)


def test_phase2_grader_rejects_a_naive_post_init_timestamp(
    case_python: Path, tmp_path: Path
) -> None:
    """A post-init timestamp without a UTC offset fails the timezone check."""
    files = _models(_good(_loaded()), NAIVE_POST_INIT_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (TIMEZONE_CHECK,)


def test_phase2_grader_rejects_source_text_that_only_names_timezone(
    case_python: Path, tmp_path: Path
) -> None:
    """A timezone name elsewhere in the module cannot make a naive value aware."""
    files = _models(_good(_loaded()), SPELLING_ONLY_TIMEZONE_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (TIMEZONE_CHECK,)


def test_phase2_grader_rejects_the_invalid_pydantic_model(
    case_python: Path, tmp_path: Path
) -> None:
    """The A0 BaseModel fails positional construction and timestamp freshness."""
    files = _models(_good(_loaded()), BASE_MODEL_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == tuple(sorted((POSITIONAL_CHECK, TIMEZONE_CHECK)))


def test_phase2_grader_rejects_fewer_than_three_seeds(
    case_python: Path, tmp_path: Path
) -> None:
    """Two readable seeds fail only the seed-list size check."""
    files = _models(_good(_loaded()), TWO_SEEDS_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (SEED_COUNT_CHECK,)


def test_phase2_grader_rejects_a_missing_exact_seed_text(
    case_python: Path, tmp_path: Path
) -> None:
    """Three readable seeds still require the exact scope-creep text."""
    files = _models(_good(_loaded()), MISSING_SCOPE_MODELS)
    assert _grader_failures(tmp_path, case_python, files) == (SCOPE_CHECK,)
