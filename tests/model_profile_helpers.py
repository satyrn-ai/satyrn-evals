"""Explicit model settings for tests that select a model without generating one."""

from __future__ import annotations

from satyrn_evals.sandbox.model_profile import ModelSettings

MODEL_SHA256: str = "f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d"


def model_settings() -> ModelSettings:
    """Return one complete explicit model settings value for a test."""
    return ModelSettings(
        id="qwen3.8-27b",
        sha256=MODEL_SHA256,
        context_window=32768,
        max_output_tokens=4096,
        seed=1,
        temperature=0.0,
        top_p=1.0,
    )
