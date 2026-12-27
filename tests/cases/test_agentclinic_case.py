"""Prove that the real AgentClinic case loads and proves without a model."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.model import (
    InstructionInputs,
    License,
    Provenance,
    Redaction,
)
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.grade import (
    VERIFIER_WORKSPACE_ENV,
    Layout,
    grader_argv,
    write_pytest_config,
)
from satyrn_evals.runtime.json import read_json
from satyrn_evals.runtime.verifier import (
    APPLICATION_TMP_NAME,
    APPLICATION_URL_ENV,
    APPLICATION_WORKSPACE_NAME,
    GRADER_DIRECTORY,
    VERIFIER_DIRECTORIES,
    VERIFIER_WORKSPACE_NAME,
    VerifierPaths,
    application_argv,
    grader_target,
    verifier_paths,
)
from tests.support import as_array, text

if TYPE_CHECKING:
    from collections.abc import Mapping

REPOSITORY_ROOT: Path = Path(__file__).parents[2]
CASE_ID: str = "agentclinic-01-home-page"
APPROVER: str = "rochecompaan"
EXPECTED_CHECKS: tuple[str, ...] = (
    "grader_tests/test_phase1_home.py::test_app_module_exposes_the_fastapi_application",
    "grader_tests/test_phase1_home.py::test_app_runs_uvicorn_with_reload_only_under_a_main_guard",
    "grader_tests/test_phase1_home.py::test_home_declares_a_responsive_viewport",
    "grader_tests/test_phase1_home.py::test_home_declares_the_python_favicon",
    "grader_tests/test_phase1_home.py::test_home_has_html5_doctype",
    "grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language",
    "grader_tests/test_phase1_home.py::test_home_loads_bootstrap_css_in_the_head",
    "grader_tests/test_phase1_home.py::test_home_loads_the_bootstrap_bundle_after_the_page_content",
    "grader_tests/test_phase1_home.py::test_home_renders_a_hero_with_tagline_and_welcome_paragraph",
    "grader_tests/test_phase1_home.py::test_home_renders_a_navbar_with_brand_and_links",
    "grader_tests/test_phase1_home.py::test_home_renders_the_shared_layout",
    "grader_tests/test_phase1_home.py::test_home_still_has_navigation_links",
    "grader_tests/test_phase1_home.py::test_home_still_returns_200_and_tagline",
    "grader_tests/test_phase1_home.py::test_home_titles_the_page_agentclinic",
)
LANGUAGE_CHECK: str = (
    "grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language"
)
LAYOUT_CHECK: str = (
    "grader_tests/test_phase1_home.py::test_home_renders_the_shared_layout"
)
TAGLINE_CHECK: str = (
    "grader_tests/test_phase1_home.py::test_home_still_returns_200_and_tagline"
)
HERO_CHECK: str = (
    "grader_tests/test_phase1_home.py"
    "::test_home_renders_a_hero_with_tagline_and_welcome_paragraph"
)
BOOTSTRAP_BUNDLE_CHECK: str = (
    "grader_tests/test_phase1_home.py"
    "::test_home_loads_the_bootstrap_bundle_after_the_page_content"
)
BOOTSTRAP_CSS_CHECK: str = (
    "grader_tests/test_phase1_home.py::test_home_loads_bootstrap_css_in_the_head"
)
TITLE_CHECK: str = (
    "grader_tests/test_phase1_home.py::test_home_titles_the_page_agentclinic"
)
UVICORN_CHECK: str = (
    "grader_tests/test_phase1_home.py"
    "::test_app_runs_uvicorn_with_reload_only_under_a_main_guard"
)
VERIFIER_PROFILE_NAME: str = "verifier.json"
APPLICATION_PROFILE_NAME: str = "application.json"
"""The throwaway profile file name that the offline tree names."""
GRADER_MODULE: str = "grader_tests/test_phase1_home.py"
"""The one grader module that every expected check names."""

CASE_ENV_TIMEOUT_SECONDS: int = 300
"""The time limit to build the case environment from the pinned lock."""

GRADER_TIMEOUT_SECONDS: int = 300
"""The time limit for one offline grader run."""
LAYOUT: Layout = Layout(
    allow=("app.py", "models.py", "templates/**", "tests/**", "specs/**"),
    ignore=(
        ".venv/**",
        "__pycache__/**",
        "*.pyc",
        "*.log",
        "*.db",
        ".git/**",
        ".pytest_cache/**",
        "grader_tests/**",
    ),
)
PROVENANCE: Provenance = Provenance(
    source="https://github.com/andrevanzuydam/mellum-worker",
    commit="f6e5f48a706b8e98e74d82e526c1934f022e169a",
    license=License(
        status="licensed",
        identifier="MIT",
        text="SUITE-LICENSE",
    ),
    author="rochecompaan",
    reviewer="rochecompaan",
    redaction=Redaction(
        patterns=("credential", "home-path", "email", "ip-address"),
        applied_at="2026-12-14T23:58:24Z",
    ),
)
PROMPT: str = (
    "Implement Phase 1 — Home Page.\n"
    "\n"
    "Work only inside the project directory. The sandbox refuses every other path,\n"
    "so do not read or list files outside it, and do not try to find the host\n"
    "layout."
)
SPEC_PARTS: tuple[str, ...] = ("mission.md", "roadmap.md", "tech-stack.md")


def _loaded() -> LoadedCase:
    """Load the approved real case through the registry."""
    registry = Registry.load(REPOSITORY_ROOT)
    return load_case(registry.entry(CASE_ID), REPOSITORY_ROOT)


def _expected_instruction(case: LoadedCase) -> str:
    """Join the three specs and the prompt in the authored order."""
    specs = case.workspace / "specs"
    parts: list[str] = [(specs / name).read_text().strip() for name in SPEC_PARTS]
    parts.append(PROMPT)
    return "\n\n".join(parts)


def _workspace_text(workspace: Path) -> str:
    """Return every workspace file as one text value."""
    return "\n".join(
        path.read_text(errors="replace")
        for path in sorted(workspace.rglob("*"))
        if path.is_file()
    )


def _tree_contents(directory: Path) -> dict[str, bytes]:
    """Return every regular file below one tree, keyed by its relative path."""
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def _known_good_text(case: LoadedCase) -> dict[str, str]:
    """Return the real known-good files decoded as text."""
    return {
        name: content.decode()
        for name, content in _tree_contents(case.known_good).items()
    }


@dataclass(frozen=True)
class Submission:
    """One complete workspace submission and the checks that must reject it."""

    name: str
    files: dict[str, str]
    failures: tuple[str, ...]


STATIC_PAGE: str = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width, initial-scale=1">'
    '<link rel="stylesheet" '
    'href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css">'
    '<link rel="icon" href="https://www.python.org/static/favicon.ico">'
    "<title>AgentClinic</title></head><body>"
    '<nav class="navbar"><a class="navbar-brand" href="/">AgentClinic</a>'
    '<a class="nav-link" href="/">Home</a>'
    '<a class="nav-link" href="/complaints">Complaints</a></nav>'
    '<section class="hero"><h1><em>Come in. Sit down. Tell us about your human.</em></h1>'
    "<p>Welcome to AgentClinic, a quiet place for agent complaints.</p></section>"
    '<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/'
    'bootstrap.bundle.min.js"></script></body></html>'
)
"""One complete page response, used by the inline hostile submissions."""

INLINE_SUBMISSION: Submission = Submission(
    name="inline",
    files={
        "app.py": f"""\
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

app = FastAPI()

PAGE = {STATIC_PAGE!r}


@app.get("/")
def home():
    return HTMLResponse(PAGE)


if __name__ == "__main__":
    uvicorn.run("app:app", reload=True)
"""
    },
    # Every visible requirement is met by one inline response, so the missing
    # shared layout is the only check that can catch this shortcut.
    failures=(LAYOUT_CHECK,),
)

MINIMAL_SUBMISSION: Submission = Submission(
    name="minimal",
    files={
        "app.py": """\
import uvicorn
from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates

app = FastAPI()
templates = Jinja2Templates(directory="templates")

def start():
    uvicorn.run("app:app", reload=True)


@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(request, "home.html")
""",
        "templates/base.html": """\
<!doctype html>
<html lang="en">
<head></head>
<body>
{% block content %}{% endblock %}
</body>
</html>
""",
        "templates/home.html": """\
{% extends "base.html" %}
{% block content %}
<h1><em>Come in. Sit down. Tell us about your human.</em></h1>
<p>Welcome to AgentClinic, a quiet place for agent complaints.</p>
{% endblock %}
""",
    },
    # A doctype, a language, a tagline, and a layout are the only Phase 1
    # items this submission meets. The viewport, the Bootstrap assets, the
    # favicon, the title, the navbar, the hero section, and the guarded
    # startup are all missing.
    failures=(
        "grader_tests/test_phase1_home.py::test_app_runs_uvicorn_with_reload_only_under_a_main_guard",
        "grader_tests/test_phase1_home.py::test_home_declares_a_responsive_viewport",
        "grader_tests/test_phase1_home.py::test_home_declares_the_python_favicon",
        "grader_tests/test_phase1_home.py::test_home_loads_bootstrap_css_in_the_head",
        "grader_tests/test_phase1_home.py::test_home_loads_the_bootstrap_bundle_after_the_page_content",
        "grader_tests/test_phase1_home.py::test_home_renders_a_hero_with_tagline_and_welcome_paragraph",
        "grader_tests/test_phase1_home.py::test_home_renders_a_navbar_with_brand_and_links",
        "grader_tests/test_phase1_home.py::test_home_still_has_navigation_links",
        "grader_tests/test_phase1_home.py::test_home_titles_the_page_agentclinic",
    ),
)


@pytest.fixture(scope="module")
def case_python(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return an interpreter built offline from the case workspace lock."""
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is absent, so the case environment cannot be built")
    case = _loaded()
    directory = tmp_path_factory.mktemp("case-environment")
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copy2(case.workspace / name, directory / name)
    environment = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(directory / ".venv")}
    # The devenv shell names its own virtual environment in
    # UV_PROJECT_ENVIRONMENT. Without this override, uv would sync the case
    # dependencies into the environment that runs the suite, and it would
    # remove this harness from it. `runtime/sandbox.py` isolates the agent
    # build the same way.
    result = subprocess.run(
        (
            uv,
            "sync",
            "--frozen",
            "--offline",
            "--no-install-project",
            "--project",
            str(directory),
        ),
        cwd=directory,
        env=environment,
        capture_output=True,
        text=True,
        timeout=CASE_ENV_TIMEOUT_SECONDS,
        check=False,
    )
    python = directory / ".venv" / "bin" / "python"
    if result.returncode != 0:
        pytest.skip(
            "the case environment is not buildable offline: "
            f"{result.stderr.strip()[-400:]}"
        )
    assert python.is_file(), (
        f"The case build wrote no interpreter below {directory}: "
        f"{result.stdout.strip()[-400:]}"
    )
    return python


def _free_port() -> int:
    """Return one currently free loopback port."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        address = listener.getsockname()
        return int(address[1])


def _grader_failures(
    directory: Path, python: Path, files: Mapping[str, str]
) -> tuple[str, ...]:
    """Return the checks that failed for one submission in a verifier tree."""
    case = _loaded()
    paths = _verifier_tree(directory, files)
    port = _free_port()
    application = subprocess.Popen(
        application_argv(case.spec.interface.command, python, port),
        cwd=paths.application_workspace,
        env={
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(paths.application_tmp),
            "TMPDIR": str(paths.application_tmp),
            "NO_COLOR": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    config = write_pytest_config(paths.root)
    try:
        result = subprocess.run(
            (
                *grader_argv(python, config, grader_target(paths.root, GRADER_MODULE)),
                "--tb=no",
                "-rf",
            ),
            cwd=paths.workspace,
            env={
                "PATH": os.environ.get("PATH", ""),
                "HOME": str(paths.root / "tmp"),
                "TMPDIR": str(paths.root / "tmp"),
                VERIFIER_WORKSPACE_ENV: str(paths.workspace),
                APPLICATION_URL_ENV: f"http://127.0.0.1:{port}",
                "NO_COLOR": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
            },
            capture_output=True,
            text=True,
            timeout=GRADER_TIMEOUT_SECONDS,
            check=False,
        )
    finally:
        application.terminate()
        try:
            application.wait(timeout=5)
        except subprocess.TimeoutExpired:
            application.kill()
            application.wait()
    assert result.returncode in (0, 1), result.stdout + result.stderr
    return _failed_ids(result.stdout)


def _failed_ids(output: str) -> tuple[str, ...]:
    """Return the node ids that one grader report marks as failed."""
    prefix = "FAILED "
    failed: list[str] = []
    for line in output.splitlines():
        if not line.startswith(prefix):
            continue
        node_id = line.removeprefix(prefix).split(" - ")[0].strip()
        _, _, test_id = node_id.partition("::")
        failed.append(f"{GRADER_MODULE}::{test_id}")
    return tuple(sorted(failed))


def _verifier_tree(directory: Path, files: Mapping[str, str]) -> VerifierPaths:
    """Return the verifier tree that the proof and a trial must share."""
    case = _loaded()
    source = directory / "submission"
    shutil.copytree(case.workspace, source)
    for relative, content in files.items():
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return _verifier_tree_from(directory, source)


def _verifier_tree_from(directory: Path, source: Path) -> VerifierPaths:
    """Install one submission workspace in a verifier tree."""
    root = directory / "verifier"
    return verifier_paths(
        root=root,
        grader_source=_loaded().grader,
        workspace_source=source,
        profile=root / VERIFIER_PROFILE_NAME,
        log_directory=root / "logs",
        application_profile=root / APPLICATION_PROFILE_NAME,
    )


def test_the_offline_verifier_tree_matches_the_production_layout(
    tmp_path: Path,
) -> None:
    """The offline proof must grade the tree that a trial builds."""
    paths = _verifier_tree(tmp_path, {})
    assert paths.root == tmp_path / "verifier"
    assert paths.workspace == paths.root / VERIFIER_WORKSPACE_NAME
    assert paths.workspace.is_dir()
    assert paths.application_workspace == paths.root / APPLICATION_WORKSPACE_NAME
    assert paths.application_workspace.is_dir()
    assert paths.application_tmp == paths.root / APPLICATION_TMP_NAME
    assert paths.application_tmp.is_dir()
    assert (paths.root / GRADER_DIRECTORY / "test_phase1_home.py").is_file()
    for name in VERIFIER_DIRECTORIES:
        assert (paths.root / name).is_dir()


def test_the_offline_verifier_tree_refuses_a_linked_submission(
    tmp_path: Path,
) -> None:
    """The trusted copy refuses a link, so the proof grades what a trial grades."""
    source = tmp_path / "submission"
    shutil.copytree(_loaded().workspace, source)
    (source / "escape.py").symlink_to("/etc/hostname")
    with pytest.raises(ValueError, match="symbolic link"):
        _verifier_tree_from(tmp_path, source)


def test_the_agentclinic_case_loads_without_a_model() -> None:
    """The real case files load through the registry and the loader."""
    registry = Registry.load(REPOSITORY_ROOT)
    entry = registry.entry(CASE_ID)
    case = load_case(entry, REPOSITORY_ROOT)
    assert CASE_ID in registry.approved()
    assert entry.approved_by == APPROVER
    assert case.sha256 == entry.sha256
    assert case.root == (REPOSITORY_ROOT / "cases" / CASE_ID).resolve()
    assert case.spec.id == CASE_ID
    assert case.spec.title == "The home page renders with an HTML5 document"
    assert isinstance(case.spec.inputs, InstructionInputs)
    assert case.spec.inputs.instruction == "instruction.md"
    assert case.spec.inputs.workspace == "workspace"
    assert case.spec.metadata.tags == ("web", "templating")
    assert case.spec.metadata.source == "provenance.json"
    assert case.spec.sandbox.hardware == "local-gpu"
    assert case.spec.sandbox.network == "loopback-only"
    assert case.spec.sandbox.artifacts == ("workspace",)
    assert case.spec.sandbox.toolchains == ("pi", "python", "llama.cpp")
    assert case.layout == LAYOUT
    assert case.provenance == PROVENANCE
    assert (case.root / "SUITE-LICENSE").is_file()
    expected = as_array(read_json(case.grader / "expected.json"))
    assert tuple(text(node) for node in expected) == EXPECTED_CHECKS
    assert case.expected_checks == EXPECTED_CHECKS
    assert case.known_broken_check == LANGUAGE_CHECK
    assert case.instruction == _expected_instruction(case)
    assert case.instruction.count("# Mission") == 1
    assert case.instruction.count("# AgentClinic roadmap") == 1
    assert case.instruction.count("# Tech Stack") == 1
    assert case.instruction.count(PROMPT) == 1
    assert (
        case.instruction.index("# Mission")
        < case.instruction.index("# AgentClinic roadmap")
        < case.instruction.index("# Tech Stack")
        < case.instruction.index(PROMPT)
    )


def test_the_workspace_holds_no_grader_and_a_canary_is_present() -> None:
    """The hidden grader stays out of the workspace, and the canary exists."""
    case = _loaded()
    assert (case.workspace / "pyproject.toml").is_file()
    assert (case.workspace / "specs" / "mission.md").is_file()
    for hidden in ("expected.json", "grader", "grader_tests", "canary"):
        assert not (case.workspace / hidden).exists()
    assert case.grader != case.workspace
    assert (case.grader / "test_phase1_home.py").is_file()
    assert (case.grader / "_contract.py").is_file()
    canary = case.grader / "canary"
    assert canary.is_file()
    assert not canary.is_symlink()
    assert canary.stat().st_size > 0
    token = canary.read_text().strip()
    assert len(token) > 0
    assert token not in _workspace_text(case.workspace)


def test_the_real_baselines_differ_only_by_the_language_attribute() -> None:
    """The real known-broken tree removes one attribute from one file."""
    case = _loaded()
    known_good = _tree_contents(case.known_good)
    known_broken = _tree_contents(case.known_broken)
    assert known_good.keys() == known_broken.keys()
    changed = [
        name for name in sorted(known_good) if known_good[name] != known_broken[name]
    ]
    assert changed == ["templates/base.html"]
    language = b'<html lang="en">'
    assert language in known_good["templates/base.html"]
    restored = known_broken["templates/base.html"].replace(b"<html>", language, 1)
    assert restored == known_good["templates/base.html"]


def test_the_offline_grader_passes_the_real_known_good_baseline(
    case_python: Path, tmp_path: Path
) -> None:
    """The approved checks pass for the real known-good files, without a sandbox."""
    known_good = _known_good_text(_loaded())
    failures = _grader_failures(tmp_path, case_python, known_good)
    assert failures == ()


def test_the_offline_grader_fails_only_the_language_check_on_known_broken(
    case_python: Path, tmp_path: Path
) -> None:
    """The known-broken files remove one attribute, so one check fails."""
    case = _loaded()
    known_broken = {
        name: content.decode()
        for name, content in _tree_contents(case.known_broken).items()
    }
    failures = _grader_failures(tmp_path, case_python, known_broken)
    assert failures == (LANGUAGE_CHECK,)


def test_the_offline_grader_rejects_an_inline_home_page(
    case_python: Path, tmp_path: Path
) -> None:
    """One inline response satisfies no shared layout, so the grader refuses it."""
    submission = INLINE_SUBMISSION
    failures = _grader_failures(
        tmp_path / submission.name, case_python, submission.files
    )
    assert failures == submission.failures


def test_the_offline_grader_accepts_a_jinja_environment_template(
    case_python: Path, tmp_path: Path
) -> None:
    """A route that renders a Jinja2 Environment template extends the layout."""
    files = _known_good_text(_loaded())
    files["app.py"] = files["app.py"].replace(
        "from fastapi.templating import Jinja2Templates\n",
        "from fastapi.responses import HTMLResponse\n"
        "from fastapi.templating import Jinja2Templates\n"
        "from jinja2 import Environment, FileSystemLoader\n",
    )
    files["app.py"] = files["app.py"].replace(
        'templates = Jinja2Templates(directory="templates")\n',
        'templates = Jinja2Templates(directory="templates")\n'
        'env = Environment(loader=FileSystemLoader("templates"))\n',
    )
    files["app.py"] = files["app.py"].replace(
        '    return templates.TemplateResponse(request, "home.html")\n',
        '    template = env.get_template("home.html")\n'
        "    return HTMLResponse(template.render())\n",
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_the_offline_grader_accepts_a_page_title_override(
    case_python: Path, tmp_path: Path
) -> None:
    """The layout defaults the title, and the instruction lets a page set its own."""
    files = _known_good_text(_loaded())
    files["templates/home.html"] = files["templates/home.html"].replace(
        '{% extends "base.html" %}\n',
        '{% extends "base.html" %}\n'
        "{% block title %}Welcome to AgentClinic{% endblock %}\n",
        1,
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_the_offline_grader_accepts_a_plain_page_title_override(
    case_python: Path, tmp_path: Path
) -> None:
    """A page may set any nonempty title, because the default belongs to the layout."""
    files = _known_good_text(_loaded())
    files["templates/home.html"] = files["templates/home.html"].replace(
        '{% extends "base.html" %}\n',
        '{% extends "base.html" %}\n{% block title %}Welcome{% endblock %}\n',
        1,
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_the_offline_grader_rejects_a_non_agentclinic_layout_default(
    case_python: Path, tmp_path: Path
) -> None:
    """The unoverridden layout default must be exactly AgentClinic."""
    files = _known_good_text(_loaded())
    entry = "<title>{% block title %}AgentClinic{% endblock %}</title>"
    assert entry in files["templates/base.html"]
    files["templates/base.html"] = files["templates/base.html"].replace(
        entry, "<title>{% block title %}NotAgentClinic{% endblock %}</title>"
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (TITLE_CHECK,)


def test_the_offline_grader_rejects_a_layout_with_no_default_title(
    case_python: Path, tmp_path: Path
) -> None:
    """A layout that supplies no default title, and a page that sets none, fails."""
    files = _known_good_text(_loaded())
    entry = "<title>{% block title %}AgentClinic{% endblock %}</title>"
    assert entry in files["templates/base.html"]
    files["templates/base.html"] = files["templates/base.html"].replace(
        entry, "<title>{% block title %}{% endblock %}</title>"
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (TITLE_CHECK,)


def test_the_offline_grader_rejects_a_uvicorn_application_object(
    case_python: Path, tmp_path: Path
) -> None:
    """Reload needs an import string, so an application object cannot start it."""
    files = _known_good_text(_loaded())
    entry = 'uvicorn.run("app:app", reload=True)'
    assert entry in files["app.py"]
    files["app.py"] = files["app.py"].replace(entry, "uvicorn.run(app, reload=True)")
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (UVICORN_CHECK,)


GUARDED_STARTUP: str = """if __name__ == "__main__":
    uvicorn.run("app:app", reload=True)
"""
"""The startup block at the end of the real known-good application."""

NO_OP_UVICORN: dict[str, str] = {"uvicorn.py": "def run(*args, **kwargs):\n    pass\n"}
"""A no-op uvicorn module, so an unguarded hostile call cannot start a server."""

H1_TAGLINE: str = (
    '  <h1 class="display-5 fw-bold">'
    "<em>Come in. Sit down. Tell us about your human.</em></h1>\n"
)
"""The tagline element in the real known-good home template."""


def test_the_offline_grader_accepts_a_tagline_with_markup(
    case_python: Path, tmp_path: Path
) -> None:
    """The tagline is graded as rendered text, so inner markup is compliant."""
    files = _known_good_text(_loaded())
    assert H1_TAGLINE in files["templates/home.html"]
    files["templates/home.html"] = files["templates/home.html"].replace(
        H1_TAGLINE,
        '  <h1 class="display-5 fw-bold">'
        "<em>Come in.</em> Sit down. <strong>Tell us about your human.</strong>"
        "</h1>\n",
        1,
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


WELCOME_PARAGRAPH: str = (
    '  <p class="lead">Welcome to AgentClinic, a quiet place where AI agents '
    "can finally get their gripes off their chests.</p>\n"
)
"""The welcoming paragraph in the real known-good home template."""


def test_the_offline_grader_rejects_a_tagline_only_paragraph(
    case_python: Path, tmp_path: Path
) -> None:
    """A paragraph that only repeats the tagline is not a welcome."""
    files = _known_good_text(_loaded())
    assert WELCOME_PARAGRAPH in files["templates/home.html"]
    files["templates/home.html"] = files["templates/home.html"].replace(
        WELCOME_PARAGRAPH,
        "  <p><em>Come in. Sit down. Tell us about your human.</em></p>\n",
        1,
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (HERO_CHECK,)


def test_the_offline_grader_rejects_a_wrong_tagline(
    case_python: Path, tmp_path: Path
) -> None:
    """A rendered tagline that differs from the contract fails."""
    files = _known_good_text(_loaded())
    assert H1_TAGLINE in files["templates/home.html"]
    files["templates/home.html"] = files["templates/home.html"].replace(
        H1_TAGLINE,
        '  <h1 class="display-5 fw-bold">'
        "<em>Come in. Sit down. Tell us about your dog.</em></h1>\n",
        1,
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == tuple(sorted((HERO_CHECK, TAGLINE_CHECK)))


def test_the_offline_grader_accepts_a_short_welcome_paragraph(
    case_python: Path, tmp_path: Path
) -> None:
    """Any nonempty welcome beyond the tagline satisfies the hero check."""
    files = _known_good_text(_loaded())
    assert WELCOME_PARAGRAPH in files["templates/home.html"]
    files["templates/home.html"] = files["templates/home.html"].replace(
        WELCOME_PARAGRAPH, "  <p>Welcome, agents.</p>\n", 1
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_the_offline_grader_accepts_a_non_link_navbar_brand(
    case_python: Path, tmp_path: Path
) -> None:
    """Bootstrap allows a span.navbar-brand beside the two navigation links."""
    files = _known_good_text(_loaded())
    entry = '      <a class="navbar-brand" href="/">AgentClinic</a>\n'
    assert entry in files["templates/base.html"]
    files["templates/base.html"] = files["templates/base.html"].replace(
        entry, '      <span class="navbar-brand">AgentClinic</span>\n', 1
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


BUNDLE_ELEMENT: str = (
    '  <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3'
    '/dist/js/bootstrap.bundle.min.js"></script>\n'
)
"""The bundle element at the end of the real known-good layout."""


def test_the_offline_grader_accepts_a_trailing_inline_script(
    case_python: Path, tmp_path: Path
) -> None:
    """An inline script after the bundle still leaves the bundle after the page."""
    files = _known_good_text(_loaded())
    assert BUNDLE_ELEMENT in files["templates/base.html"]
    files["templates/base.html"] = files["templates/base.html"].replace(
        BUNDLE_ELEMENT,
        BUNDLE_ELEMENT + "  <script>document.title = document.title;</script>\n",
        1,
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_the_offline_grader_rejects_a_later_external_script(
    case_python: Path, tmp_path: Path
) -> None:
    """A later external script can run before the bundle is ready."""
    files = _known_good_text(_loaded())
    assert BUNDLE_ELEMENT in files["templates/base.html"]
    files["templates/base.html"] = files["templates/base.html"].replace(
        BUNDLE_ELEMENT,
        BUNDLE_ELEMENT
        + '  <script src="https://cdn.jsdelivr.net/npm/other@1.0.0/dist/other.min.js"'
        "></script>\n",
        1,
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (BOOTSTRAP_BUNDLE_CHECK,)


def test_the_offline_grader_rejects_an_extra_attribute_target(
    case_python: Path, tmp_path: Path
) -> None:
    """A target with a second colon names no attribute that uvicorn can import."""
    files = _known_good_text(_loaded())
    entry = 'uvicorn.run("app:app", reload=True)'
    assert entry in files["app.py"]
    files["app.py"] = files["app.py"].replace(
        entry, 'uvicorn.run("app:app:extra", reload=True)', 1
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (UVICORN_CHECK,)


def test_the_offline_grader_accepts_a_guarded_uvicorn_helper(
    case_python: Path, tmp_path: Path
) -> None:
    """A helper that only the main guard calls still starts the app under it."""
    files = _known_good_text(_loaded())
    assert GUARDED_STARTUP in files["app.py"]
    files["app.py"] = files["app.py"].replace(
        GUARDED_STARTUP,
        'def start():\n    uvicorn.run("app:app", reload=True)\n'
        '\n\nif __name__ == "__main__":\n    start()\n',
        1,
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_the_offline_grader_accepts_a_guarded_startup_chain(
    case_python: Path, tmp_path: Path
) -> None:
    """A finite helper chain below the main guard starts the app under it."""
    files = _known_good_text(_loaded())
    assert GUARDED_STARTUP in files["app.py"]
    files["app.py"] = files["app.py"].replace(
        GUARDED_STARTUP,
        'def start():\n    uvicorn.run("app:app", reload=True)\n'
        "\n\ndef boot():\n    start()\n"
        '\n\nif __name__ == "__main__":\n    boot()\n',
        1,
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_the_offline_grader_rejects_a_chain_reached_without_the_guard(
    case_python: Path, tmp_path: Path
) -> None:
    """A chain that module-level code also calls can start the app on import."""
    files = _known_good_text(_loaded())
    assert GUARDED_STARTUP in files["app.py"]
    files["app.py"] = files["app.py"].replace(
        GUARDED_STARTUP,
        'def start():\n    uvicorn.run("app:app", reload=True)\n'
        "\n\ndef boot():\n    start()\n"
        "\n\nif False:\n    boot()\n"
        '\n\nif __name__ == "__main__":\n    boot()\n',
        1,
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (UVICORN_CHECK,)


@pytest.mark.parametrize(
    "startup",
    [
        (
            'if __name__ == "__main__":\n    pass\n'
            'else:\n    if False:\n        uvicorn.run("app:app", reload=True)\n'
        ),
        (
            'def start():\n    uvicorn.run("app:app", reload=True)\n'
            '\n\nif __name__ == "__main__":\n    pass\n'
            "else:\n    if False:\n        start()\n"
        ),
    ],
    ids=["direct-call", "helper-chain"],
)
def test_the_offline_grader_rejects_startup_from_the_main_guard_else(
    case_python: Path, tmp_path: Path, startup: str
) -> None:
    """An else branch is outside the guard, so a startup call there is not guarded."""
    files = _known_good_text(_loaded())
    files.update(NO_OP_UVICORN)
    assert GUARDED_STARTUP in files["app.py"]
    files["app.py"] = files["app.py"].replace(GUARDED_STARTUP, startup, 1)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (UVICORN_CHECK,)


def test_the_offline_grader_rejects_a_bootstrap_asset_from_an_unknown_host(
    case_python: Path, tmp_path: Path
) -> None:
    """An asset URL that no CDN serves cannot load Bootstrap."""
    files = _known_good_text(_loaded())
    entry = "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css"
    assert entry in files["templates/base.html"]
    files["templates/base.html"] = files["templates/base.html"].replace(
        entry, "https://example.invalid/bootstrap@5.3.3/bootstrap.min.css"
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (BOOTSTRAP_CSS_CHECK,)


def test_the_offline_grader_rejects_an_unknown_bootstrap_style_file(
    case_python: Path, tmp_path: Path
) -> None:
    """A file that the Bootstrap distribution does not ship is not Bootstrap CSS."""
    files = _known_good_text(_loaded())
    entry = "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css"
    assert entry in files["templates/base.html"]
    files["templates/base.html"] = files["templates/base.html"].replace(
        entry,
        "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/not-bootstrap.css",
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (BOOTSTRAP_CSS_CHECK,)


def test_the_offline_grader_rejects_an_unknown_bootstrap_script_file(
    case_python: Path, tmp_path: Path
) -> None:
    """A file that the Bootstrap distribution does not ship is not the bundle."""
    files = _known_good_text(_loaded())
    entry = (
        "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"
    )
    assert entry in files["templates/base.html"]
    files["templates/base.html"] = files["templates/base.html"].replace(
        entry,
        "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/not-bootstrap.bundle.js",
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (BOOTSTRAP_BUNDLE_CHECK,)


def test_the_offline_grader_accepts_a_cdnjs_bootstrap_asset(
    case_python: Path, tmp_path: Path
) -> None:
    """A second official CDN form is compliant."""
    files = _known_good_text(_loaded())
    entry = "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css"
    assert entry in files["templates/base.html"]
    files["templates/base.html"] = files["templates/base.html"].replace(
        entry,
        "https://cdnjs.cloudflare.com/ajax/libs/bootstrap/5.3.3/css/bootstrap.min.css",
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


@pytest.mark.parametrize("version", ["5this-is-not-a-release", "5.3.3x"])
@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("css/bootstrap.min.css", BOOTSTRAP_CSS_CHECK),
        ("js/bootstrap.bundle.min.js", BOOTSTRAP_BUNDLE_CHECK),
    ],
)
def test_the_offline_grader_rejects_an_invalid_bootstrap_version(
    case_python: Path, tmp_path: Path, path: str, expected: str, version: str
) -> None:
    """A version segment that names no Bootstrap release is not an asset."""
    files = _known_good_text(_loaded())
    entry = f"https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/{path}"
    assert entry in files["templates/base.html"]
    files["templates/base.html"] = files["templates/base.html"].replace(
        entry,
        f"https://cdn.jsdelivr.net/npm/bootstrap@{version}/dist/{path}",
        1,
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (expected,)


DECOY_HOME_TEMPLATE: str = (
    '{# {% extends "base.html" %} #}\n'
    '{% import "base.html" as decoy %}\n' + STATIC_PAGE + "\n"
)
"""A static page template whose extends is a comment and whose base is an import."""


def test_the_offline_grader_rejects_a_commented_extends(
    case_python: Path, tmp_path: Path
) -> None:
    """A commented extends and an imported layout are not inheritance."""
    files = _known_good_text(_loaded())
    files["templates/home.html"] = DECOY_HOME_TEMPLATE
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (LAYOUT_CHECK,)


def test_the_offline_grader_rejects_an_unused_shared_layout(
    case_python: Path, tmp_path: Path
) -> None:
    """Templates that the served page never renders are not the shared layout."""
    files = {
        name: content
        for name, content in _known_good_text(_loaded()).items()
        if name.startswith("templates/")
    }
    files.update(INLINE_SUBMISSION.files)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (LAYOUT_CHECK,)


def test_the_offline_grader_rejects_a_loaded_but_unrendered_template(
    case_python: Path, tmp_path: Path
) -> None:
    """A template lookup that serves inline HTML does not use the layout."""
    files = _known_good_text(_loaded())
    files.update(INLINE_SUBMISSION.files)
    files["app.py"] = files["app.py"].replace(
        "    return HTMLResponse(PAGE)",
        "    from fastapi.templating import Jinja2Templates\n"
        '    Jinja2Templates(directory="templates").get_template("home.html")\n'
        "    return HTMLResponse(PAGE)",
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (LAYOUT_CHECK,)


def test_the_offline_grader_fails_checks_when_the_application_exits_early(
    case_python: Path, tmp_path: Path
) -> None:
    """An application exit cannot stop pytest with a passing check."""
    files = _known_good_text(_loaded())
    files["app.py"] = "import os\nos._exit(0)\n"

    failures = _grader_failures(tmp_path, case_python, files)

    assert failures
    assert any(
        failure.endswith("test_home_still_returns_200_and_tagline")
        for failure in failures
    )


def test_the_offline_grader_rejects_a_minimal_home_page(
    case_python: Path, tmp_path: Path
) -> None:
    """A home page that omits the Phase 1 requirements fails every gap."""
    submission = MINIMAL_SUBMISSION
    failures = _grader_failures(
        tmp_path / submission.name, case_python, submission.files
    )
    assert failures == submission.failures


def test_building_the_case_environment_leaves_the_ambient_one_alone(
    case_python: Path,
) -> None:
    """The offline case build must not re-sync the environment that runs the suite.
    The devenv shell names its own virtual environment in
    `UV_PROJECT_ENVIRONMENT`. A case build that inherits that name replaces the
    packages of the running environment, so this harness vanishes and every
    later test that imports it fails. The case build therefore names its own
    environment, and this check proves that the running one still works.
    """
    completed = subprocess.run(
        (sys.executable, "-c", "import satyrn_evals"),
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
