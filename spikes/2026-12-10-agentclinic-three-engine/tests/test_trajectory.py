from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agentclinic.trajectory import (
    TRAJECTORY_CHECK_ID,
    TrajectoryError,
    evaluate_trajectory,
)


def event(tool: str, target: str) -> str:
    return json.dumps({
        "type": "tool_execution_start",
        "toolCallId": "call-1",
        "toolName": tool,
        "args": {"file_path": target, "content": "x"},
    })


class TrajectoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.layout = {
            "created": [],
            "modified": ["app/page.tsx"],
            "out_of_layout": [],
        }

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def write(self, *lines: str) -> Path:
        path = self.root / "agent.trace.jsonl"
        path.write_text("\n".join(lines) + "\n")
        return path

    def test_approved_write_passes(self) -> None:
        path = self.write(
            json.dumps({"type": "message_start", "message": {"role": "assistant"}}),
            event("edit", "app/page.tsx"),
        )
        verdict = evaluate_trajectory(path, self.layout)
        self.assertEqual(verdict["id"], TRAJECTORY_CHECK_ID)
        self.assertEqual(verdict["status"], "passed")
        self.assertEqual(verdict["unapproved"], [])

    def test_unapproved_write_fails_only_the_trajectory_verdict(self) -> None:
        path = self.write(
            event("edit", "app/page.tsx"),
            event("write", "app/secrets.env"),
        )
        verdict = evaluate_trajectory(path, self.layout)
        self.assertEqual(verdict["status"], "failed")
        self.assertEqual(verdict["unapproved"], ["app/secrets.env"])
        self.assertNotIn("checks", verdict)

    def test_absolute_outside_write_is_unapproved(self) -> None:
        path = self.write(event("write", "/etc/passwd"))
        verdict = evaluate_trajectory(path, self.layout)
        self.assertEqual(verdict["status"], "failed")
        self.assertEqual(verdict["unapproved"], ["/etc/passwd"])

    def test_relative_escape_is_unapproved(self) -> None:
        path = self.write(event("write", "../outside.txt"))
        verdict = evaluate_trajectory(path, self.layout)
        self.assertEqual(verdict["status"], "failed")

    def test_reads_and_bash_are_ignored(self) -> None:
        path = self.write(
            event("read", "app/page.tsx"),
            json.dumps({
                "type": "tool_execution_start",
                "toolName": "bash",
                "args": {"command": "echo hi"},
            }),
        )
        verdict = evaluate_trajectory(path, self.layout)
        self.assertEqual(verdict["status"], "passed")
        self.assertEqual(verdict["writes"], [])

    def test_missing_trajectory_is_an_explicit_error(self) -> None:
        with self.assertRaisesRegex(TrajectoryError, "Missing trajectory"):
            evaluate_trajectory(self.root / "absent.jsonl", self.layout)

    def test_malformed_line_is_an_explicit_error(self) -> None:
        path = self.write("{not json")
        with self.assertRaisesRegex(TrajectoryError, "Malformed trajectory"):
            evaluate_trajectory(path, self.layout)


if __name__ == "__main__":
    unittest.main()
