"""Report AgentClinic workspace layout without owning sandbox processes."""

from __future__ import annotations

import json
from pathlib import Path

from agentclinic.task import SUITE
from agentclinic.verifier_common import build_check_results, snapshot_hashes
from agentclinic.verifier_common import layout_report as shared_layout_report

__all__ = ["build_check_results", "layout_report", "snapshot_hashes"]


def layout_report(workspace: Path, pristine: dict[str, str]) -> dict:
    layout = json.loads((SUITE / "layout.json").read_text())
    return shared_layout_report(workspace, pristine, layout)
