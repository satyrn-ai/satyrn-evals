"""Generate Harbor inputs from the canonical AgentClinic task."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from agentclinic.task import ROOT, SUITE, load_instruction
from agentclinic.verifier_common import snapshot_hashes

TRACKED_TASK = ROOT / "harbor/agentclinic"


def generate_harbor_inputs(destination: Path) -> None:
    environment = destination / "environment"
    if environment.exists():
        shutil.rmtree(environment)
    shutil.copytree(
        SUITE / "base",
        environment,
        ignore=shutil.ignore_patterns("__pycache__", ".venv"),
    )
    tests = destination / "tests"
    tests.mkdir(parents=True, exist_ok=True)
    (destination / "instruction.md").write_text(load_instruction() + "\n")
    for name in ("expected.json", "layout.json"):
        shutil.copy2(SUITE / name, tests / name)
    (tests / "pristine.json").write_text(
        json.dumps(snapshot_hashes(SUITE / "base"), indent=2) + "\n"
    )
    shutil.copy2(ROOT / "agentclinic/verifier_common.py", tests / "verifier_common.py")
    grader = tests / "grader_tests"
    if grader.exists():
        shutil.rmtree(grader)
    shutil.copytree(SUITE / "grader", grader)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path, nargs="?", default=TRACKED_TASK)
    args = parser.parse_args()
    generate_harbor_inputs(args.destination)
    print(f"Generated Harbor inputs in {args.destination}")


if __name__ == "__main__":
    main()
