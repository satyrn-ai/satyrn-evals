"""Test the AgentClinic layout and title checks on alternate valid and edge renders."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.cases.agentclinic_helpers import (
    TITLE_CHECK,
    _grader_failures,
    known_good_text,
    loaded,
)


@pytest.mark.parametrize("render_kind", ["constant", "render_html"])
def test_the_offline_grader_accepts_alternate_home_renders(
    case_python: Path, tmp_path: Path, render_kind: str
) -> None:
    """A constant name or a rendered HTML string still serves the layout."""
    files = known_good_text(loaded())
    route_block = (
        '@app.get("/")\n'
        "def home(request: Request):\n"
        '    return templates.TemplateResponse(request, "home.html")\n'
    )
    assert route_block in files["app.py"]
    app_src = files["app.py"]
    if render_kind == "constant":
        replacement = (
            'HOME = "home.html"\n\n\n'
            '@app.get("/")\n'
            "def home(request: Request):\n"
            "    return templates.TemplateResponse(request, HOME)\n"
        )
    else:
        app_src = app_src.replace(
            "from fastapi.responses import RedirectResponse",
            "from fastapi.responses import HTMLResponse, RedirectResponse",
            1,
        )
        replacement = (
            '@app.get("/")\n'
            "def home(request: Request):\n"
            "    return HTMLResponse(\n"
            '        templates.get_template("home.html").render(request=request)\n'
            "    )\n"
        )
    files["app.py"] = app_src.replace(route_block, replacement, 1)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


@pytest.mark.parametrize(
    ("entry", "expected_failures"),
    [
        (
            (
                "<title>{# default #}{% block page_title %}"
                "AgentClinic{% endblock %}</title>"
            ),
            (),
        ),
        (
            '<title>{{ title or "AgentClinic" }}</title>',
            (TITLE_CHECK,),
        ),
    ],
    ids=["block-name-and-comment", "dynamic-fallback"],
)
def test_the_offline_grader_parses_the_layout_title_ast(
    case_python: Path,
    tmp_path: Path,
    entry: str,
    expected_failures: tuple[str, ...],
) -> None:
    """Static text passes with any block name or comment. Jinja output fails."""
    files = known_good_text(loaded())
    original = "<title>{% block title %}AgentClinic{% endblock %}</title>"
    assert original in files["templates/base.html"]
    files["templates/base.html"] = files["templates/base.html"].replace(
        original, entry, 1
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == expected_failures
