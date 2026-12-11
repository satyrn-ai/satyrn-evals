from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from agentclinic.harbor_task import generate_harbor_inputs
from agentclinic.task import ROOT


class HarborGenerationTests(unittest.TestCase):
    def test_generator_reproduces_tracked_canonical_inputs(self) -> None:
        tracked = ROOT / "harbor/agentclinic"
        with tempfile.TemporaryDirectory() as temporary:
            generated = Path(temporary)
            generate_harbor_inputs(generated)
            relative_files = [
                "instruction.md",
                "tests/expected.json",
                "tests/layout.json",
                "tests/pristine.json",
                "tests/verifier_common.py",
            ]
            relative_files += [
                path.relative_to(tracked).as_posix()
                for path in sorted((tracked / "tests/grader_tests").rglob("*"))
                if path.is_file()
            ]
            relative_files += [
                path.relative_to(tracked).as_posix()
                for path in sorted((tracked / "environment").rglob("*"))
                if path.is_file()
            ]
            for relative in relative_files:
                with self.subTest(file=relative):
                    self.assertEqual(
                        (generated / relative).read_bytes(),
                        (tracked / relative).read_bytes(),
                    )


if __name__ == "__main__":
    unittest.main()
