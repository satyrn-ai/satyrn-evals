"""Pin the Phase 2 HTTP board and workspace layout regressions."""

from __future__ import annotations

from pathlib import Path

import pytest

from satyrn_evals.runtime.grade import layout_report, pristine_map
from tests.cases.agentclinic_phase2_fixtures import (
    NESTED_AND_EXTRA_CARDS,
    UNRELATED_CARD,
)
from tests.cases.agentclinic_phase2_helpers import (
    CARD_COUNT_CHECK,
    CARD_DETAIL_CHECK,
    RETURNS_200_CHECK,
    _build_case_python,
    _good,
    _grader_failures,
    _loaded,
)

DATE_RENDER: str = '{{ complaint.timestamp.strftime("%Y-%m-%d") }}'

PREFIX_NAMES_SHARED_TEXT_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


complaints = [
    Complaint("Ann", "Scope creep never ends."),
    Complaint("Anna", "Scope creep never ends."),
    Complaint("Cleo", "The feedback changes every time I fix the last round."),
]
"""

OVERLAPPING_TEXT_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


complaints = [
    Complaint("Bolt", "Scope creep"),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "The feedback changes every time I fix the last round."),
]
"""


@pytest.fixture(scope="module")
def case_python(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the case interpreter without changing the suite environment."""
    return _build_case_python(tmp_path_factory)


def test_phase2_grader_accepts_iso_datetime_card_dates(
    case_python: Path, tmp_path: Path
) -> None:
    """An ISO timestamp with a T separator supplies the full seed date."""
    files = _good(_loaded())
    template = files["templates/complaints.html"]
    files["templates/complaints.html"] = template.replace(
        DATE_RENDER,
        "{{ complaint.timestamp.isoformat() }}",
    )
    assert "isoformat" in files["templates/complaints.html"]
    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_accepts_prefix_names_with_shared_text(
    case_python: Path, tmp_path: Path
) -> None:
    """A unique card assignment permits prefix names and repeated text."""
    files = _good(_loaded())
    files["models.py"] = PREFIX_NAMES_SHARED_TEXT_MODELS

    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_accepts_overlapping_complaint_text(
    case_python: Path, tmp_path: Path
) -> None:
    """A unique card assignment permits one complaint text to contain another."""
    files = _good(_loaded())
    files["models.py"] = OVERLAPPING_TEXT_MODELS

    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_rejects_duplicate_ambiguous_cards(
    case_python: Path, tmp_path: Path
) -> None:
    """Duplicate matching cards do not have a unique full assignment."""
    files = _good(_loaded())
    files["models.py"] += "\ncomplaints.append(complaints[1])\n"

    failures = _grader_failures(tmp_path, case_python, files)

    assert failures == tuple(sorted((CARD_COUNT_CHECK, CARD_DETAIL_CHECK)))


def test_phase2_grader_rejects_one_outer_card_for_every_complaint(
    case_python: Path, tmp_path: Path
) -> None:
    """One shared outer card cannot supply a unique full assignment."""
    files = _good(_loaded())
    template = files["templates/complaints.html"]
    files["templates/complaints.html"] = template.replace(
        "{% for complaint in complaints %}",
        '<div class="card" id="complaint-wrapper">\n{% for complaint in complaints %}',
        1,
    ).replace("{% endfor %}", "{% endfor %}\n</div>", 1)
    assert 'id="complaint-wrapper"' in files["templates/complaints.html"]

    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == tuple(sorted((CARD_COUNT_CHECK, CARD_DETAIL_CHECK)))


def test_phase2_grader_ignores_nested_and_unrelated_cards(
    case_python: Path, tmp_path: Path
) -> None:
    """Only outermost cards that match seeds affect the complaint count."""
    files = _good(_loaded())
    template = files["templates/complaints.html"]
    outer_card_end = "</p>\n  </div>\n</div>\n{% endfor %}"
    replacement = "</p>\n  </div>\n" + NESTED_AND_EXTRA_CARDS + "</div>\n{% endfor %}"
    assert outer_card_end in template
    files["templates/complaints.html"] = template.replace(
        outer_card_end, replacement, 1
    ).replace("{% endfor %}", "{% endfor %}\n" + UNRELATED_CARD, 1)
    assert _grader_failures(tmp_path, case_python, files) == ()


def test_phase2_grader_rejects_a_complaints_redirect(
    case_python: Path, tmp_path: Path
) -> None:
    """A redirect to a valid board does not satisfy the direct 200 contract."""
    files = _good(_loaded())
    app_source = (
        files["app.py"]
        .replace(
            "from fastapi import FastAPI, Request\n",
            "from fastapi import FastAPI, Request\n"
            "from fastapi.responses import RedirectResponse\n",
            1,
        )
        .replace('@app.get("/complaints")', '@app.get("/complaints-final")', 1)
    )
    main_guard = '\n\nif __name__ == "__main__":'
    redirect_route = """

@app.get("/complaints")
def complaints_redirect():
    return RedirectResponse("/complaints-final", status_code=302)
"""
    assert main_guard in app_source
    files["app.py"] = app_source.replace(main_guard, redirect_route + main_guard, 1)
    failures = _grader_failures(tmp_path, case_python, files)
    assert RETURNS_200_CHECK in failures


def test_phase2_grader_rejects_two_digit_card_years(
    case_python: Path, tmp_path: Path
) -> None:
    """A two-digit year does not supply the four-digit seed year."""
    files = _good(_loaded())
    template = files["templates/complaints.html"]
    files["templates/complaints.html"] = template.replace(
        DATE_RENDER,
        '{{ complaint.timestamp.strftime("%y-%m-%d") }}',
    )
    assert "%y-%m-%d" in files["templates/complaints.html"]
    assert _grader_failures(tmp_path, case_python, files) == (CARD_DETAIL_CHECK,)


def test_phase2_grader_rejects_a_card_date_that_differs_from_the_seed(
    case_python: Path, tmp_path: Path
) -> None:
    """A four-digit date must show the year of its own seed timestamp."""
    files = _good(_loaded())
    template = files["templates/complaints.html"]
    files["templates/complaints.html"] = template.replace(
        DATE_RENDER,
        "{{ complaint.timestamp.replace(year=complaint.timestamp.year - 1)"
        '.strftime("%Y-%m-%d") }}',
    )
    assert "timestamp.year - 1" in files["templates/complaints.html"]
    assert _grader_failures(tmp_path, case_python, files) == (CARD_DETAIL_CHECK,)


@pytest.mark.parametrize(
    "date_render",
    [
        pytest.param(
            '{{ complaint.timestamp.strftime("%Y-%d-%m") }}', id="swapped-iso"
        ),
        pytest.param(
            '{{ complaint.timestamp.replace(month=3).strftime("%Y-%m-%d") }}',
            id="incorrect-month",
        ),
        pytest.param(
            '{{ complaint.timestamp.replace(day=3).strftime("%Y-%m-%d") }}',
            id="incorrect-day",
        ),
    ],
)
def test_phase2_grader_rejects_incorrect_card_months_and_days(
    case_python: Path, tmp_path: Path, date_render: str
) -> None:
    """A card date must show the month and day of its own seed timestamp."""
    files = _good(_loaded())
    files["models.py"] += (
        "\nfor complaint in complaints:\n"
        "    complaint.timestamp = datetime(2026, 1, 2, tzinfo=timezone.utc)\n"
    )
    assert "datetime(2026, 1, 2" in files["models.py"]
    template = files["templates/complaints.html"]
    files["templates/complaints.html"] = template.replace(DATE_RENDER, date_render)
    assert date_render in files["templates/complaints.html"]
    assert _grader_failures(tmp_path, case_python, files) == (CARD_DETAIL_CHECK,)


def test_phase2_grader_rejects_a_board_without_complaint_context(
    case_python: Path, tmp_path: Path
) -> None:
    """A board without its complaint context fails only the two card checks."""
    files = _good(_loaded())
    files["app.py"] = files["app.py"].replace(
        "    return templates.TemplateResponse(\n"
        '        request, "complaints.html", {"complaints": complaints}\n'
        "    )\n",
        '    return templates.TemplateResponse(request, "complaints.html")\n',
    )
    assert '"complaints": complaints' not in files["app.py"]
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == tuple(sorted((CARD_COUNT_CHECK, CARD_DETAIL_CHECK)))


def test_phase2_layout_ignores_pydantic_ai_harness_spill(tmp_path: Path) -> None:
    """A harness spill file does not count as a workspace change."""
    case = _loaded()
    workspace = tmp_path / "workspace"
    for relative, content in _good(case).items():
        target = workspace / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    pristine = pristine_map(workspace)
    spill = workspace / ".pydantic-ai-harness" / "spill.json"
    spill.parent.mkdir()
    spill.write_text("{}\n", encoding="utf-8")

    report = layout_report(workspace, pristine, case.layout)

    assert report.created == ()
    assert report.modified == ()
    assert report.out_of_layout == ()
