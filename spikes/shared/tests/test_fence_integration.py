"""Opt-in integration tests with the real pinned Fence executable."""

import os
import unittest

from tests.sandbox_integration import SandboxIntegrationMixin


@unittest.skipUnless(os.environ.get("SATYRN_REAL_FENCE") == "1", "real Fence qualification")
class RealFenceTests(SandboxIntegrationMixin, unittest.IsolatedAsyncioTestCase):
    provider_name = "fence"


if __name__ == "__main__":
    unittest.main()
