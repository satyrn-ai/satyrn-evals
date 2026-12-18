"""Read the pinned tool revisions that the package ships."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.fields import (
    require_float,
    require_int,
    require_object,
    require_string,
)

SOURCE_PATH: Path = Path(__file__).resolve().parents[1] / "SOURCE.json"


def pinned_block(name: str) -> dict[str, JsonValue]:
    """Return one named block from the packaged SOURCE.json."""
    source = read_json(SOURCE_PATH)
    if isinstance(source, dict):
        return require_object(source.get(name), f"SOURCE.json {name}")
    raise ValueError(f"{SOURCE_PATH} must contain a JSON object")


def pinned_string(block: dict[str, JsonValue], key: str) -> str:
    """Return one non-empty string from a pinned block."""
    return require_string(block.get(key), f"SOURCE.json {key}")


def pinned_int(block: dict[str, JsonValue], key: str) -> int:
    """Return one integer from a pinned block."""
    return require_int(block.get(key), f"SOURCE.json {key}")


def pinned_float(block: dict[str, JsonValue], key: str) -> float:
    """Return one number from a pinned block as a float."""
    return require_float(block.get(key), f"SOURCE.json {key}")


@dataclass(frozen=True)
class ModelPin:
    """The pinned model and the sampling that every phase serves."""

    id: str
    """The served model id. Pi adds its provider prefix to this id."""

    sha256: str
    """The digest of the pinned weights. A host profile must name them."""

    context_window: int
    """The context window that the inference server serves."""

    max_output_tokens: int
    """The output limit that one chat request asks for by default."""

    seed: int
    """The sampling seed that the server and every request use."""

    temperature: float
    """The sampling temperature that every request uses."""

    top_p: float
    """The nucleus sampling value that every request uses."""

    def chat_payload(
        self,
        messages: list[JsonValue],
        *,
        max_tokens: int | None = None,
        chat_template_kwargs: dict[str, JsonValue] | None = None,
    ) -> dict[str, JsonValue]:
        """Return one deterministic chat completion request for this pin."""
        payload: dict[str, JsonValue] = {
            "model": self.id,
            "messages": messages,
            "temperature": self.temperature,
            "top_p": self.top_p,
            "max_tokens": self.max_output_tokens if max_tokens is None else max_tokens,
            "seed": self.seed,
        }
        if chat_template_kwargs is not None:
            payload["chat_template_kwargs"] = chat_template_kwargs
        return payload

    def server_arguments(self) -> tuple[str, ...]:
        """Return the pinned model arguments of the inference server."""
        return (
            "--ctx-size",
            str(self.context_window),
            "--seed",
            str(self.seed),
            "--alias",
            self.id,
        )


def model_pin() -> ModelPin:
    """Return the pinned model block as one typed value."""
    block = pinned_block("model")
    return ModelPin(
        id=pinned_string(block, "id"),
        sha256=pinned_string(block, "sha256"),
        context_window=pinned_int(block, "context_window"),
        max_output_tokens=pinned_int(block, "max_output_tokens"),
        seed=pinned_int(block, "seed"),
        temperature=pinned_float(block, "temperature"),
        top_p=pinned_float(block, "top_p"),
    )


def model_context_window() -> int:
    """Return the context window of the pinned model.

    The public budget names the pinned model's context, so it reads the
    value from SOURCE.json and does not keep a second copy that can drift.
    """
    return model_pin().context_window
