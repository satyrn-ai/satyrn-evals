"""Prove the real AgentClinic case with the real provider on a qualified host."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from satyrn_evals.cases.fixture import prove
from satyrn_evals.sandbox.contract import load_host_profile
from satyrn_evals.sandbox.model_profile import load_model_profile
from satyrn_evals.sandbox.provider import create_provider
from tests.cases.agentclinic_helpers import EXPECTED_CHECKS, LANGUAGE_CHECK, loaded

HOST_PROFILE: str | None = os.environ.get("SATYRN_HOST_PROFILE") or None
MODEL_PROFILE: str | None = os.environ.get("SATYRN_MODEL_PROFILE") or None


@pytest.mark.skipif(
    HOST_PROFILE is None or MODEL_PROFILE is None,
    reason=(
        "SATYRN_HOST_PROFILE or SATYRN_MODEL_PROFILE is absent, so the sandbox "
        "proof cannot start"
    ),
)
def test_the_agentclinic_case_proves_in_the_sandbox() -> None:
    """Prove both baselines with the real provider on a qualified host."""
    profile_path = os.environ.get("SATYRN_HOST_PROFILE")
    assert profile_path is not None
    model_profile_path = os.environ.get("SATYRN_MODEL_PROFILE")
    assert model_profile_path is not None
    load_model_profile(Path(model_profile_path))
    host = load_host_profile(Path(profile_path))
    provider = create_provider("nono", host)
    case = loaded()
    result = prove(case, provider)
    assert result.passed is True
    assert [check.id for check in result.known_good] == list(EXPECTED_CHECKS)
    assert all(check.status == "passed" for check in result.known_good)
    failed = [check.id for check in result.known_broken if check.status == "failed"]
    assert failed == [LANGUAGE_CHECK]
