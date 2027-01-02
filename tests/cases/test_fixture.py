"""Prove the fixture proof: comparison, copies, profiles, and the canary."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Literal, override

import pytest

from satyrn_evals.cases.fixture import ProofFault, prove
from satyrn_evals.cases.loader import LoadedCase
from satyrn_evals.cases.model import CheckId
from satyrn_evals.nono.provider import NonoProvider
from satyrn_evals.runtime.attempt import mechanical_status_for, status_for
from satyrn_evals.runtime.grade import check_exit_kind, check_exit_owner
from satyrn_evals.runtime.record import Status
from satyrn_evals.runtime.verifier import PROBE_RESULT_ENV
from satyrn_evals.sandbox.contract import HostProfile, NonoProviderConfig
from satyrn_evals.sandbox.process import (
    CommandRequest,
    CommandResult,
    ProcessRunner,
)
from satyrn_evals.sandbox.profile import PreflightResult, ProfileRequest
from tests.attempt_helpers import OneShotRunner, grade_with

DOCTYPE_CHECK: CheckId = "grader_tests/test_home.py::test_home_has_html5_doctype"
LANGUAGE_CHECK: CheckId = (
    "grader_tests/test_home.py::test_home_html_element_declares_english_language"
)
RETURN_CHECK: CheckId = (
    "grader_tests/test_home.py::test_home_still_returns_200_and_tagline"
)
NAV_CHECK: CheckId = "grader_tests/test_home.py::test_home_still_has_navigation_links"
CHECKS: tuple[CheckId, ...] = (
    DOCTYPE_CHECK,
    LANGUAGE_CHECK,
    RETURN_CHECK,
    NAV_CHECK,
)
CANARY: str = "fixture-proof-canary-a41c7d"
MISSING_CHECK: CheckId = "grader_tests/test_absent.py::test_absent"

GRADER_TESTS: str = """\
def test_home_has_html5_doctype() -> None:
    pass


def test_home_html_element_declares_english_language() -> None:
    pass


def test_home_still_returns_200_and_tagline() -> None:
    pass


def test_home_still_has_navigation_links() -> None:
    pass
"""


def _prepare_case(case: LoadedCase) -> LoadedCase:
    """Add the base project, the grader, and both baseline overlays."""
    (case.workspace / "pyproject.toml").write_text('[project]\nname = "alpha"\n')
    (case.workspace / "uv.lock").write_text("")
    (case.grader / "test_home.py").write_text(GRADER_TESTS)
    (case.grader / "canary").write_text(CANARY + "\n")
    baselines = (
        (case.known_good, '<html lang="en">\n'),
        (case.known_broken, "<html>\n"),
    )
    for baseline, document in baselines:
        (baseline / "app.py").write_text("# app\n")
        (baseline / "templates").mkdir()
        (baseline / "templates" / "base.html").write_text(document)
        (baseline / "templates" / "home.html").write_text("<h1>Home</h1>\n")
    return replace(
        case,
        expected_checks=CHECKS,
        known_broken_check=LANGUAGE_CHECK,
    )


def _host(root: Path) -> HostProfile:
    """Build one complete host profile with stub executables."""
    binaries = root / "host-bin"
    binaries.mkdir(parents=True)
    executables: dict[str, Path] = {}
    for name in ("pi", "python", "llama-server", "sh"):
        executable = binaries / name
        executable.write_text("#!/bin/sh\nexit 0\n")
        executable.chmod(0o755)
        executables[name] = executable
    model = root / "model.gguf"
    model.write_bytes(b"fixture model")
    return HostProfile(
        providers={"nono": NonoProviderConfig(package_revision="0.16.0+satyrn.1")},
        inference_executable=executables["llama-server"],
        inference_package_revision="fixture+revision",
        toolchain_paths={
            "pi": (executables["pi"],),
            "python": (executables["python"],),
            "llama.cpp": (executables["llama-server"],),
            "shell": (executables["sh"],),
        },
        source_path=root / "host.json",
    )


def _snapshot(workspace: Path) -> dict[str, str]:
    return {
        path.relative_to(workspace).as_posix(): path.read_text(errors="replace")
        for path in sorted(workspace.rglob("*"))
        if path.is_file()
    }


def _tree_bytes(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


class FakeProofRunner(OneShotRunner):
    """Run the real grader requests without a sandbox or a real pytest."""

    def __init__(self) -> None:
        super().__init__()
        self.snapshots: list[dict[str, str]] = []
        self.broken_failures: frozenset[CheckId] = frozenset({LANGUAGE_CHECK})
        self.good_exits: dict[CheckId, int] = {}
        self.broken_exits: dict[CheckId, int] = {}
        self.application_cleanup_error: str | None = None
        self.application_error_stage: Literal["proxy", "sandbox", "worker"] | None = (
            None
        )
        self.probe_exit_code = 0
        self.events: list[str] = []
        self.results: list[CommandResult] = []
        self.verifier_probe_results: list[dict[str, object] | None] = []

    @override
    async def start(self, request: CommandRequest) -> FakeProofRunner:
        self.requests.append(request)
        self.events.append("application")
        return self

    @override
    async def wait(self) -> CommandResult:
        """Return the result that the provider records for the application."""
        return CommandResult(
            exit_code=0,
            started_at="start",
            finished_at="stop",
            cleanup_error=self.application_cleanup_error,
            error_stage=self.application_error_stage,
        )

    @override
    async def stop(self) -> None:
        self.events.append("stop")

    async def run(self, request: CommandRequest) -> CommandResult:
        if request.profile_path.name == "probe.json":
            self.requests.append(request)
            self.events.append("probe")
            probe_result = Path(request.env[PROBE_RESULT_ENV])
            if self.probe_exit_code == 0:
                probe_result.write_text('{"fresh": true}\n')
            result = CommandResult(
                exit_code=self.probe_exit_code,
                started_at="start",
                finished_at="stop",
                cleanup_error=None,
            )
            self.results.append(result)
            return result
        self.events.append("verifier")
        target = request.argv[-1]
        relative = target.partition("grader_tests/")[2]
        assert relative, target
        node_id = f"grader_tests/{relative}"
        test_file = Path(target.partition("::")[0])
        assert test_file.is_file(), test_file
        assert request.profile_path.is_file(), request.profile_path
        snapshot = _snapshot(request.cwd)
        self.snapshots.append(snapshot)
        self.requests.append(request)
        broken = 'lang="en"' not in snapshot.get("templates/base.html", "")
        failed = broken and node_id in self.broken_failures
        forced = (self.broken_exits if broken else self.good_exits).get(node_id)
        exit_code = forced if forced is not None else (1 if failed else 0)
        if PROBE_RESULT_ENV in request.env:
            probe_result = Path(request.env[PROBE_RESULT_ENV])
            self.verifier_probe_results.append(
                json.loads(probe_result.read_text()) if probe_result.exists() else None
            )
        result = CommandResult(
            exit_code=exit_code,
            started_at="start",
            finished_at="stop",
            cleanup_error=None,
        )
        self.results.append(result)
        return result


class FaultingStopRunner(FakeProofRunner):
    """A runner whose grader raises and whose application does not stop."""

    def __init__(self) -> None:
        super().__init__()
        self.stopped: bool = False

    @override
    async def run(self, request: CommandRequest) -> CommandResult:
        raise RuntimeError("the grader command failed")

    @override
    async def stop(self) -> None:
        self.stopped = True
        raise RuntimeError("the application did not stop")


class FakeProofProvider:
    """Expose a host profile and delegate profiles to the real Nono builder."""

    def __init__(self, host: HostProfile) -> None:
        self.host = host
        self.runner = FakeProofRunner()
        self.preflight_calls: int = 0
        self.profile_requests: list[ProfileRequest] = []
        self._profiles = NonoProvider(host)

    def preflight(self, trial_root: Path) -> PreflightResult:
        self.preflight_calls += 1
        return PreflightResult(
            version="fixture",
            package_revision="0.16.0+satyrn.1",
            capabilities=("fixture",),
        )

    def write_profile(self, request: ProfileRequest, destination: Path) -> str:
        self.profile_requests.append(request)
        return self._profiles.write_profile(request, destination)

    def create_runner(self) -> ProcessRunner:
        return self.runner

    def package_revision(self) -> str:
        return "0.16.0+satyrn.1"


def _proof(tmp_path: Path, case: LoadedCase) -> tuple[LoadedCase, FakeProofProvider]:
    prepared = _prepare_case(case)
    provider = FakeProofProvider(_host(tmp_path / "host"))
    return prepared, provider


def _case_with_probe(case: LoadedCase) -> LoadedCase:
    interface = case.spec.interface.model_copy(update={"probe": "application_probe.py"})
    (case.grader / "application_probe.py").write_text("print('probe')\n")
    return replace(case, spec=case.spec.model_copy(update={"interface": interface}))


def test_known_good_passes_every_check(tmp_path: Path, loaded_case: LoadedCase) -> None:
    case, provider = _proof(tmp_path, loaded_case)

    result = prove(case, provider)

    assert result.passed is True
    assert [check.id for check in result.known_good] == list(CHECKS)
    assert all(
        check.status == "passed" and check.exit_code == 0 for check in result.known_good
    )
    assert [request.phase for request in provider.profile_requests] == [
        "inference",
        "verifier",
        "application",
        "inference",
        "verifier",
        "application",
    ]
    assert all(
        request.hardware is False
        for request in provider.profile_requests
        if request.phase == "inference"
    )


def test_a_probe_proof_uses_the_same_fresh_lifecycle_for_every_check(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    case, provider = _proof(tmp_path, _case_with_probe(loaded_case))

    result = prove(case, provider)

    assert result.passed is True
    assert [request.phase for request in provider.profile_requests[:4]] == [
        "inference",
        "verifier",
        "application",
        "application",
    ]
    assert provider.profile_requests[3].probe_script is not None
    assert provider.profile_requests[3].scratch_root.name == "probe-results"
    assert provider.runner.events == [
        "probe",
        "application",
        "verifier",
        "stop",
    ] * (2 * len(CHECKS))
    assert provider.runner.verifier_probe_results == [{"fresh": True}] * (
        2 * len(CHECKS)
    )


def test_known_broken_fails_only_the_named_check(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    case, provider = _proof(tmp_path, loaded_case)

    result = prove(case, provider)

    failed = [check.id for check in result.known_broken if check.status == "failed"]
    assert failed == [LANGUAGE_CHECK]
    assert all(
        check.status == "passed"
        for check in result.known_broken
        if check.id != LANGUAGE_CHECK
    )
    assert result.passed is True


@pytest.mark.parametrize(
    ("exit_code", "stage"),
    [(125, "provider"), (124, "provider"), (2, "case")],
)
def test_a_broken_exit_that_is_not_a_check_result_fails_the_proof(
    tmp_path: Path, loaded_case: LoadedCase, exit_code: int, stage: str
) -> None:
    """A sandbox fault, a timeout, or a pytest error is not a check failure.

    The known-broken baseline needs exactly one check that fails with the
    pytest failure code. An infrastructure exit says nothing about whether
    the grader detects the intended defect, so it must stop the proof.
    """
    case, provider = _proof(tmp_path, loaded_case)
    provider.runner.broken_exits = {LANGUAGE_CHECK: exit_code}

    with pytest.raises(ProofFault) as caught:
        prove(case, provider)

    assert caught.value.stage == stage
    assert LANGUAGE_CHECK in str(caught.value)
    assert str(exit_code) in str(caught.value)


@pytest.mark.parametrize(
    ("exit_code", "record_status"),
    [
        (2, "grader_failed"),
        (7, "grader_failed"),
        (124, "stopped"),
        (125, "sandbox_failed"),
    ],
)
def test_the_proof_and_the_record_share_one_exit_taxonomy(
    tmp_path: Path,
    loaded_case: LoadedCase,
    exit_code: int,
    record_status: Status,
) -> None:
    """One exit code must mean the same thing to the proof and to the record.

    The proof maps an infrastructure exit to the party that owns it, and the
    record maps the same code to a mechanical failure. If one side reported a
    check result for a code that the other called infrastructure, the two
    verdicts would contradict each other.
    """
    case, provider = _proof(tmp_path, loaded_case)
    provider.runner.broken_exits = {LANGUAGE_CHECK: exit_code}
    grade = grade_with(LANGUAGE_CHECK, exit_code=exit_code)

    with pytest.raises(ProofFault) as caught:
        prove(case, provider)

    assert check_exit_kind(exit_code) == "infrastructure"
    assert caught.value.stage == check_exit_owner(exit_code)
    assert status_for(0, grade) == record_status
    assert mechanical_status_for(None, grade, (LANGUAGE_CHECK,)) == "invalid"


@pytest.mark.parametrize(("exit_code", "expected"), [(0, "passed"), (1, "failed")])
def test_the_record_reads_a_check_result_as_the_taxonomy_does(
    exit_code: int, expected: str
) -> None:
    """A check result must never be read as a fault, or the reverse."""
    grade = grade_with(LANGUAGE_CHECK, exit_code=exit_code)

    assert check_exit_kind(exit_code) == expected
    assert status_for(0, grade) == expected
    assert mechanical_status_for(None, grade, (LANGUAGE_CHECK,)) == "valid"


def test_known_broken_that_fails_two_checks_fails_the_proof(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    case, provider = _proof(tmp_path, loaded_case)
    provider.runner.broken_failures = frozenset({LANGUAGE_CHECK, NAV_CHECK})

    result = prove(case, provider)

    failed = [check.id for check in result.known_broken if check.status == "failed"]
    assert failed == [LANGUAGE_CHECK, NAV_CHECK]
    assert all(check.status == "passed" for check in result.known_good)
    assert result.passed is False


def test_known_broken_that_fails_only_another_check_fails_the_proof(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    case, provider = _proof(tmp_path, loaded_case)
    provider.runner.broken_failures = frozenset({NAV_CHECK})

    result = prove(case, provider)

    failed = [check.id for check in result.known_broken if check.status == "failed"]
    assert failed == [NAV_CHECK]
    assert all(check.status == "passed" for check in result.known_good)
    assert result.passed is False


def test_canary_is_absent_from_every_workspace_snapshot(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    case, provider = _proof(tmp_path, loaded_case)
    before = _tree_bytes(case.root)

    result = prove(case, provider)

    assert result.passed is True
    assert _tree_bytes(case.root) == before
    assert provider.runner.snapshots
    for snapshot in provider.runner.snapshots:
        assert CANARY not in "\n".join(snapshot.values())

    (case.workspace / "leak.txt").write_text(CANARY + "\n")
    leaked = FakeProofProvider(_host(tmp_path / "leaked-host"))
    with pytest.raises(ProofFault) as caught:
        prove(case, leaked)
    assert caught.value.stage == "case"
    assert "leaks the canary" in str(caught.value)
    assert "leak.txt" in str(caught.value)
    assert CANARY not in str(caught.value)
    assert leaked.runner.requests == []


def test_an_absent_canary_is_an_intentional_opt_out(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    case, provider = _proof(tmp_path, loaded_case)
    (case.grader / "canary").unlink()

    result = prove(case, provider)

    assert result.passed is True
    assert provider.preflight_calls == 2
    assert len(provider.profile_requests) == 6
    assert len(provider.runner.requests) == 4 * len(CHECKS)
    assert len(provider.runner.snapshots) == 2 * len(CHECKS)


def test_an_empty_canary_stops_the_proof_before_any_work(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    case, provider = _proof(tmp_path, loaded_case)
    (case.grader / "canary").write_text("")

    with pytest.raises(ProofFault) as caught:
        prove(case, provider)

    assert caught.value.stage == "case"
    assert provider.preflight_calls == 0
    assert provider.profile_requests == []
    assert provider.runner.requests == []


def test_a_non_regular_canary_stops_the_proof_before_any_work(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    case, provider = _proof(tmp_path, loaded_case)
    canary = case.grader / "canary"
    canary.unlink()
    canary.mkdir()

    with pytest.raises(ProofFault) as caught:
        prove(case, provider)

    assert caught.value.stage == "case"
    assert provider.preflight_calls == 0
    assert provider.profile_requests == []
    assert provider.runner.requests == []


def test_a_missing_expected_grader_file_is_a_case_fault(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    case, provider = _proof(tmp_path, loaded_case)
    case = replace(case, expected_checks=(MISSING_CHECK,))

    with pytest.raises(ProofFault) as caught:
        prove(case, provider)

    assert caught.value.stage == "case"
    assert "test_absent.py" in str(caught.value)
    assert provider.runner.requests == []


def test_a_stop_fault_does_not_replace_the_grader_fault(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    """A fault of the stop must not hide the fault of the check.

    The proof reports the party that owns the failure. If the stop fault won,
    the real grader failure would be lost.
    """
    case, provider = _proof(tmp_path, loaded_case)
    provider.runner = FaultingStopRunner()

    with pytest.raises(ProofFault) as caught:
        prove(case, provider)

    assert provider.runner.stopped is True
    assert caught.value.stage == "provider"
    assert "the grader command failed" in str(caught.value)
    assert "the application did not stop" not in str(caught.value)


def test_an_application_fault_fails_the_proof(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    """An application sandbox or cleanup fault is a provider fault.

    The provider records the fault on the command, and the stop does not
    raise it. The proof must read it from the application result, or a broken
    application sandbox becomes a failed check with no fault.
    """
    case, provider = _proof(tmp_path, loaded_case)
    provider.runner.application_error_stage = "sandbox"
    provider.runner.application_cleanup_error = "sandbox: the profile was rejected"

    with pytest.raises(ProofFault) as caught:
        prove(case, provider)

    assert caught.value.stage == "provider"
    assert "application sandbox" in str(caught.value)


def test_an_application_cleanup_fault_fails_the_proof(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    case, provider = _proof(tmp_path, loaded_case)
    provider.runner.application_cleanup_error = "kill: operation not permitted"

    with pytest.raises(ProofFault) as caught:
        prove(case, provider)

    assert caught.value.stage == "provider"
    assert "application cleanup" in str(caught.value)


def test_known_broken_differs_only_by_missing_language(
    loaded_case: LoadedCase,
) -> None:
    case = _prepare_case(loaded_case)
    good_files = {
        path.relative_to(case.known_good)
        for path in case.known_good.rglob("*")
        if path.is_file()
    }
    broken_files = {
        path.relative_to(case.known_broken)
        for path in case.known_broken.rglob("*")
        if path.is_file()
    }
    assert good_files == broken_files
    changed = [
        path
        for path in sorted(good_files)
        if (case.known_good / path).read_bytes()
        != (case.known_broken / path).read_bytes()
    ]
    assert changed == [Path("templates/base.html")]
    assert '<html lang="en">' in (case.known_good / changed[0]).read_text()
    assert "<html>" in (case.known_broken / changed[0]).read_text()


def test_qualification_fixture_is_an_overlay_on_the_base_project(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    case, provider = _proof(tmp_path, loaded_case)

    result = prove(case, provider)

    assert result.passed is True
    known_good = provider.runner.snapshots[0]
    assert "pyproject.toml" in known_good
    assert "uv.lock" in known_good
    assert "app.py" in known_good
    assert not (case.workspace / "app.py").exists()


def test_the_proof_grader_keeps_its_config_inside_the_verifier_tree(
    tmp_path: Path, loaded_case: LoadedCase
) -> None:
    case, provider = _proof(tmp_path, loaded_case)

    result = prove(case, provider)

    assert result.passed is True
    assert provider.runner.requests
    verifier_requests = [
        request for request in provider.runner.requests if "-c" in request.argv
    ]
    assert verifier_requests
    for request in verifier_requests:
        config = Path(request.argv[request.argv.index("-c") + 1])
        assert config == request.cwd.parent / "pytest.ini"
