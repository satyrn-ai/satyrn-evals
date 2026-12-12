"""Load the pinned AgentClinic task and prepare isolated workspaces."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from satyrn_sandbox.contract import load_sandbox_declaration

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = load_sandbox_declaration(ROOT / "task.json")
SUITE = ROOT / "suite"
FIXTURES = {
    "base": SUITE / "base",
    "known-good": SUITE / "fixtures/known-good",
    "known-broken": SUITE / "fixtures/known-broken",
}
INSTRUCTION_PARTS = (
    SUITE / "base/specs/mission.md",
    SUITE / "base/specs/roadmap.md",
    SUITE / "base/specs/tech-stack.md",
    SUITE / "prompts/01.md",
)


def load_instruction() -> str:
    return "\n\n".join(path.read_text().strip() for path in INSTRUCTION_PARTS)


def expected_ids() -> list[str]:
    return json.loads((SUITE / "expected.json").read_text())


def prepare_workspace(destination: Path, fixture: str = "base") -> None:
    source = FIXTURES.get(fixture)
    if source is None:
        raise ValueError(f"Unknown fixture: {fixture}")
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if fixture == "base":
        shutil.copytree(source, destination)
        return
    shutil.copytree(FIXTURES["base"], destination)
    shutil.copytree(source, destination, dirs_exist_ok=True)
