from __future__ import annotations

import unittest
from pathlib import Path

from satyrn_fence.provider import FenceProvider
from satyrn_nono.provider import NonoProvider
from satyrn_sandbox.contract import (
    FenceProviderConfig,
    HostProfile,
    NonoProviderConfig,
    ProviderConfigError,
)
from satyrn_sandbox.provider import create_provider


class ProviderFactoryTests(unittest.TestCase):
    def host(self, providers: dict | None = None) -> HostProfile:
        if providers is None:
            providers = {
                "fence": FenceProviderConfig(Path("/fence"), "0.1.68+commit"),
                "nono": NonoProviderConfig("0.16.0"),
            }
        return HostProfile(
            providers=providers,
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
        )

    def test_factory_returns_each_selected_adapter(self) -> None:
        host = self.host()
        self.assertIsInstance(create_provider("fence", host), FenceProvider)
        self.assertIsInstance(create_provider("nono", host), NonoProvider)

    def test_factory_rejects_unknown_or_empty_selection(self) -> None:
        for name in ("docker", ""):
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, "provider"):
                    create_provider(name, self.host())

    def test_factory_requires_selected_host_provider(self) -> None:
        host = self.host(
            {"fence": FenceProviderConfig(Path("/fence"), "0.1.68+commit")}
        )
        with self.assertRaisesRegex(ProviderConfigError, "nono"):
            create_provider("nono", host)

    def test_factory_has_no_default_provider(self) -> None:
        with self.assertRaises(TypeError):
            create_provider()


if __name__ == "__main__":
    unittest.main()
