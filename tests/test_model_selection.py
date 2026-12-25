"""Prove that one unchanged case runs against any selected model profile.

Two model profiles name different ids, weights, context windows, and sampling
values. One loaded case and two attempts must keep the case hash, and each
attempt must carry the model that its profile selects.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest

from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.registry import Registry
from satyrn_evals.nono.profile import build_profile
from satyrn_evals.runtime.attempt import (
    close_attempt,
    grade_attempt_async,
    prepare_attempt,
    run_agent_async,
    write_public_record,
)
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.sandbox import AttemptSandbox, AttemptStageError
from satyrn_evals.sandbox.agent import PI_AGENT, SUBSTITUTE_AGENT, AgentSpec
from satyrn_evals.sandbox.contract import load_host_profile
from satyrn_evals.sandbox.model_profile import ModelProfile, load_model_profile
from tests.attempt_helpers import (
    FakeProvider,
    FakeRunner,
    FakeServer,
    write_sandbox_host,
)
from tests.cases.conftest import write_case
from tests.support import as_array, as_object
from tests.support import text as as_text

if TYPE_CHECKING:
    from satyrn_evals.cases.loader import LoadedCase
    from satyrn_evals.runtime.attempt import Attempt
    from satyrn_evals.runtime.record import PublicRecord


def _model_profile(
    root: Path,
    *,
    model_id: str,
    weights: bytes,
    context_window: int,
    max_output_tokens: int,
    seed: int,
    temperature: float,
    top_p: float,
) -> ModelProfile:
    """Write one schema version 1 model profile and load it."""
    weights_path = root / f"{model_id}.gguf"
    weights_path.write_bytes(weights)
    profile_path = root / f"{model_id}.model.json"
    profile_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "model": {
                    "id": model_id,
                    "path": str(weights_path),
                    "sha256": hashlib.sha256(weights).hexdigest(),
                    "context_window": context_window,
                    "max_output_tokens": max_output_tokens,
                    "seed": seed,
                    "temperature": temperature,
                    "top_p": top_p,
                },
            }
        )
        + "\n"
    )
    return load_model_profile(profile_path)


def _sandbox_host(root: Path) -> Path:
    """Write one schema version 2 host profile with executable stubs."""
    root.mkdir(parents=True, exist_ok=True)
    return write_sandbox_host(root)


def _run_attempt(
    case: LoadedCase,
    root: Path,
    *,
    host_path: Path,
    model: ModelProfile,
    agent: AgentSpec = PI_AGENT,
) -> tuple[Attempt, FakeRunner]:
    """Run one full trial for the selected model and return its attempt."""
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_path,
        run_root=root / "run",
        model_profile=model,
        agent=agent,
    )
    attempt = prepare_attempt("pydantic-evals", config, case, agent=agent)
    runner = FakeRunner()
    provider = FakeProvider(runner)
    server = FakeServer()

    with patch(
        "satyrn_evals.runtime.sandbox.LocalModelServer.start",
        new=AsyncMock(return_value=server),
    ):
        attempt.sandbox = AttemptSandbox(attempt, provider)
        asyncio.run(run_agent_async(attempt, provider))
        asyncio.run(grade_attempt_async(attempt, provider))
        asyncio.run(close_attempt(attempt))
    return attempt, runner


def _run_trial(
    case: LoadedCase,
    root: Path,
    *,
    host_path: Path,
    model: ModelProfile,
    agent: AgentSpec = PI_AGENT,
) -> tuple[PublicRecord, FakeRunner]:
    """Run one full trial for the selected model and return its record."""
    attempt, runner = _run_attempt(
        case, root, host_path=host_path, model=model, agent=agent
    )
    return write_public_record(attempt), runner


def test_two_model_profiles_run_one_unchanged_case(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    temporary_case = write_case(repo)
    case = load_case(
        Registry.load(temporary_case.root).entry(temporary_case.entry.id),
        temporary_case.root,
    )
    host_path = _sandbox_host(tmp_path)
    first = _model_profile(
        tmp_path,
        model_id="qwen3.8-27b",
        weights=b"first model weights",
        context_window=32768,
        max_output_tokens=4096,
        seed=1,
        temperature=0.0,
        top_p=1.0,
    )
    second = _model_profile(
        tmp_path,
        model_id="llama-3.3-70b",
        weights=b"second model weights",
        context_window=65536,
        max_output_tokens=8192,
        seed=9,
        temperature=0.7,
        top_p=0.9,
    )
    first_record, first_runner = _run_trial(
        case, tmp_path / "first", host_path=host_path, model=first
    )
    second_record, second_runner = _run_trial(
        case, tmp_path / "second", host_path=host_path, model=second
    )

    assert first_record.case_sha256 == second_record.case_sha256 == case.sha256
    assert first_record.case == second_record.case == case.spec.id
    first_model = first_runner.requests[0].argv
    second_model = second_runner.requests[0].argv
    assert first_model[first_model.index("--model") + 1] == "satyrn-local/qwen3.8-27b"
    assert (
        second_model[second_model.index("--model") + 1] == "satyrn-local/llama-3.3-70b"
    )
    assert first_record.model == "satyrn-local/qwen3.8-27b"
    assert second_record.model == "satyrn-local/llama-3.3-70b"
    assert first_record.model_sha256 == first.settings.sha256
    assert second_record.model_sha256 == second.settings.sha256
    assert first_record.model_sha256 != second_record.model_sha256
    assert (
        first_record.sandbox.model_profile_sha256
        == first.profile_sha256
        != second_record.sandbox.model_profile_sha256
        == second.profile_sha256
    )


def test_the_artifact_retains_the_selected_model_profile_bytes(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    temporary_case = write_case(repo)
    case = load_case(
        Registry.load(temporary_case.root).entry(temporary_case.entry.id),
        temporary_case.root,
    )
    host_path = _sandbox_host(tmp_path)
    model = _model_profile(
        tmp_path,
        model_id="llama-3.3-70b",
        weights=b"selected model weights",
        context_window=65536,
        max_output_tokens=8192,
        seed=9,
        temperature=0.7,
        top_p=0.9,
    )
    attempt, _ = _run_attempt(
        case, tmp_path / "trial", host_path=host_path, model=model
    )

    assert (attempt.artifacts / "model-profile.json").read_bytes() == (
        model.source_path.read_bytes()
    )


def test_a_profile_change_after_load_stops_attempt_preparation(
    tmp_path: Path,
) -> None:
    """The profile file must still hold the bytes that the loader validated."""
    repo = tmp_path / "repo"
    temporary_case = write_case(repo)
    case = load_case(
        Registry.load(temporary_case.root).entry(temporary_case.entry.id),
        temporary_case.root,
    )
    host_path = _sandbox_host(tmp_path)
    model = _model_profile(
        tmp_path,
        model_id="llama-3.3-70b",
        weights=b"selected model weights",
        context_window=65536,
        max_output_tokens=8192,
        seed=9,
        temperature=0.7,
        top_p=0.9,
    )
    validated_bytes = model.source_path.read_bytes()
    model.source_path.write_bytes(validated_bytes + b"\n")
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_path,
        run_root=tmp_path / "trial" / "run",
        model_profile=model,
    )

    with pytest.raises(ValueError, match=r"model profile changed after load"):
        prepare_attempt("pydantic-evals", config, case)


def _selected_attempt(
    tmp_path: Path,
    *,
    model_id: str = "qwen3.8-27b",
    weights: bytes = b"selected model weights",
) -> Attempt:
    """Prepare one attempt whose model profile the caller can mutate."""
    repo = tmp_path / "repo"
    temporary_case = write_case(repo)
    case = load_case(
        Registry.load(temporary_case.root).entry(temporary_case.entry.id),
        temporary_case.root,
    )
    model = _model_profile(
        tmp_path,
        model_id=model_id,
        weights=weights,
        context_window=32768,
        max_output_tokens=4096,
        seed=1,
        temperature=0.0,
        top_p=1.0,
    )
    return prepare_attempt(
        "pydantic-evals",
        EngineConfig(
            sandbox_provider="nono",
            host_profile_path=_sandbox_host(tmp_path),
            run_root=tmp_path / "trial" / "run",
            model_profile=model,
        ),
        case,
    )


@pytest.mark.parametrize("trials", [1, 2], ids=["first-trial", "repeated-trial"])
def test_replaced_weights_stop_each_attempt_before_provider_work(
    tmp_path: Path, trials: int
) -> None:
    """Weights that change after load must not reach a second trial or a provider."""
    attempt = _selected_attempt(tmp_path)
    attempt.config.model_profile.path.write_bytes(b"other model weights")
    provider = FakeProvider(FakeRunner())

    for _ in range(trials):
        sandbox = AttemptSandbox(attempt, provider)
        with pytest.raises(AttemptStageError, match=r"model\.sha256 mismatch") as error:
            asyncio.run(sandbox.start_verifier())
        assert error.value.stage == "preflight"
        assert not sandbox.inference_profile_path.exists()

    assert provider.preflight_calls == 0
    assert provider.profile_writes == []


def test_the_inference_profile_grants_only_the_selected_model_weights(
    tmp_path: Path,
) -> None:
    """The rendered Nono inference profile grants model B weights, not model A."""
    repo = tmp_path / "repo"
    temporary_case = write_case(repo)
    case = load_case(
        Registry.load(temporary_case.root).entry(temporary_case.entry.id),
        temporary_case.root,
    )
    host_path = _sandbox_host(tmp_path)
    first = _model_profile(
        tmp_path,
        model_id="qwen3.8-27b",
        weights=b"first model weights",
        context_window=32768,
        max_output_tokens=4096,
        seed=1,
        temperature=0.0,
        top_p=1.0,
    )
    second = _model_profile(
        tmp_path,
        model_id="llama-3.3-70b",
        weights=b"second model weights",
        context_window=65536,
        max_output_tokens=8192,
        seed=9,
        temperature=0.7,
        top_p=0.9,
    )
    attempt = prepare_attempt(
        "pydantic-evals",
        EngineConfig(
            sandbox_provider="nono",
            host_profile_path=host_path,
            run_root=tmp_path / "trial" / "run",
            model_profile=second,
        ),
        case,
    )
    # The sandbox selects the inference request from the model profile. Only
    # the profile writer is a fake, so the real provider preflight, which
    # needs host cgroup delegation, does not run.
    provider = FakeProvider(FakeRunner())
    sandbox = AttemptSandbox(attempt, provider)
    asyncio.run(sandbox.start_verifier())
    request = next(
        write for write in provider.profile_writes if write.phase == "inference"
    )

    profile = build_profile(request, load_host_profile(host_path))
    grants = {
        as_text(grant["path"]): grant
        for grant in (as_object(item) for item in as_array(profile["filesystem"]))
    }
    assert grants[str(second.path)] == {
        "path": str(second.path),
        "kind": "file",
        "access": "read",
    }
    assert str(first.path) not in grants


def test_a_substitute_agent_names_the_selected_model_target(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    temporary_case = write_case(repo)
    case = load_case(
        Registry.load(temporary_case.root).entry(temporary_case.entry.id),
        temporary_case.root,
    )
    host_path = _sandbox_host(tmp_path)
    first = _model_profile(
        tmp_path,
        model_id="qwen3.8-27b",
        weights=b"first model weights",
        context_window=32768,
        max_output_tokens=4096,
        seed=1,
        temperature=0.0,
        top_p=1.0,
    )
    second = _model_profile(
        tmp_path,
        model_id="llama-3.3-70b",
        weights=b"second model weights",
        context_window=65536,
        max_output_tokens=8192,
        seed=9,
        temperature=0.7,
        top_p=0.9,
    )
    first_record, _ = _run_trial(
        case,
        tmp_path / "first",
        host_path=host_path,
        model=first,
        agent=SUBSTITUTE_AGENT,
    )
    second_record, _ = _run_trial(
        case,
        tmp_path / "second",
        host_path=host_path,
        model=second,
        agent=SUBSTITUTE_AGENT,
    )

    assert first_record.agent.model == second_record.agent.model == "none"
    assert first_record.model == "satyrn-local/qwen3.8-27b"
    assert second_record.model == "satyrn-local/llama-3.3-70b"
