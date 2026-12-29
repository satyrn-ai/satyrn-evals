"""Prove declaration conversion and enforcement mode dispatch."""

from __future__ import annotations

import unittest
from typing import override
from unittest.mock import Mock, patch

from satyrn_evals.nono import capabilities as nono_capabilities
from satyrn_evals.runtime.json import JsonValue


class CapabilityTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.capabilities = Mock()
        self.declaration: dict[str, JsonValue] = {
            "schema_version": 1,
            "filesystem": [],
            "network": {
                "mode": "proxy_only",
                "allowed_hosts": ["127.0.0.1", "localhost"],
            },
        }

    def test_proxy_port_builds_a_loopback_only_network(self) -> None:
        with patch(
            "satyrn_evals.nono.capabilities.CapabilitySet",
            return_value=self.capabilities,
        ):
            result = nono_capabilities.capabilities_from_declaration(
                self.declaration, proxy_port=1234
            )
        self.assertIs(result, self.capabilities)
        self.capabilities.block_network.assert_called_once_with()
        self.capabilities.allow_localhost_port.assert_called_once_with(1234)
        self.capabilities.proxy_only.assert_not_called()

    def test_proxy_handle_uses_sdk_proxy_only(self) -> None:
        proxy = Mock()
        with patch(
            "satyrn_evals.nono.capabilities.CapabilitySet",
            return_value=self.capabilities,
        ):
            nono_capabilities.capabilities_from_declaration(
                self.declaration, proxy=proxy
            )
        self.capabilities.proxy_only.assert_called_once_with(proxy)
        self.capabilities.block_network.assert_not_called()

    def test_proxy_mode_without_proxy_is_rejected(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.capabilities.CapabilitySet",
                return_value=self.capabilities,
            ),
            self.assertRaisesRegex(ValueError, "proxy"),
        ):
            nono_capabilities.capabilities_from_declaration(self.declaration)

    def test_apply_dispatch_matches_the_declaration_mode(self) -> None:
        with (
            patch.object(nono_capabilities.nono_py, "apply_seccomp") as seccomp,
            patch.object(nono_capabilities.nono_py, "apply_landlock") as landlock,
            patch.object(nono_capabilities.nono_py, "apply") as auto,
        ):
            nono_capabilities.apply_capabilities(self.capabilities, "seccomp")
            nono_capabilities.apply_capabilities(self.capabilities, "landlock")
            nono_capabilities.apply_capabilities(self.capabilities, "auto")
        seccomp.assert_called_once_with(self.capabilities)
        landlock.assert_called_once_with(self.capabilities)
        auto.assert_called_once_with(self.capabilities)


if __name__ == "__main__":
    unittest.main()
