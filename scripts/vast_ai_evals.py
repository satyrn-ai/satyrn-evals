#!/usr/bin/env python3
"""Operate Satyrn Evals on Vast AI from a fresh clone."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from satyrn_evals.vast_ai import main

if __name__ == "__main__":
    raise SystemExit(main())
