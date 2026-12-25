"""Put the copied workspace on the import path before the grader modules load."""

import os
import sys

WORKSPACE = os.environ.get("SATYRN_VERIFIER_WORKSPACE")
if not WORKSPACE:
    raise RuntimeError("The harness sets no SATYRN_VERIFIER_WORKSPACE")
if WORKSPACE not in sys.path:
    sys.path.insert(0, WORKSPACE)
