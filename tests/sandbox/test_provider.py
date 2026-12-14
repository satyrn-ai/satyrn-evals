from __future__ import annotations

import unittest
from pathlib import Path
from typing import cast

from satyrn_evals.nono.provider import NonoProvider
from satyrn_evals.sandbox.contract import (
    HostProfile,
    NonoProviderConfig,
    ProviderConfigError,
    ProviderName,
)
from satyrn_evals.sandbox.provider import create_provider


def host(providers: dict[str, NonoProviderConfig] | None = None) -> HostProfile:
    return HostProfile(
        providers=(
            {"nono": NonoProviderConfig("0.16.0")} if providers is None else providers
        ),
        inference_executable=Path("/llama-server"),
        inference_package_revision="b9190+commit",
        model_path=Path("/model.gguf"),
        model_sha256="0" * 64,
        toolchain_paths={
            "pi": (),
            "python": (),
            "llama.cpp": (),
            "shell": (),
        },
        source_path=Path("/host.json"),
    )


class ProviderFactoryTests(unittest.TestCase):
    def test_factory_returns_the_selected_adapter(self) -> None:
        provider = create_provider("nono", host())
        self.assertIsInstance(provider, NonoProvider)
        self.assertEqual(provider.package_revision(), "0.16.0")

    def test_factory_rejects_an_unknown_selection(self) -> None:
        selection: str = "docker"
        with self.assertRaisesRegex(ValueError, "provider"):
            # An unknown name is not a provider name, which the guard rejects.
            create_provider(cast("ProviderName", cast("object", selection)), host())

    def test_factory_requires_the_selected_host_provider(self) -> None:
        with self.assertRaisesRegex(ProviderConfigError, "nono"):
            create_provider("nono", host({}))


if __name__ == "__main__":
    unittest.main()
