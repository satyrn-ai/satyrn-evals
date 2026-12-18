"""Opt-in integration tests with the real pinned Nono Python SDK."""

import os
import unittest

from tests.sandbox.behavior_matrix import SandboxIntegrationMixin


@unittest.skipUnless(
    os.environ.get("SATYRN_REAL_NONO") == "1", "real Nono qualification"
)
class RealNonoTests(SandboxIntegrationMixin, unittest.IsolatedAsyncioTestCase):
    provider_name = "nono"


if __name__ == "__main__":
    unittest.main()
