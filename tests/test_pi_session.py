import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import override

from satyrn_evals.cases.registry import content_hash
from satyrn_evals.cli import main
from satyrn_evals.runtime.pi_session import PiSessionError, convert_pi_session

PATTERNS = ("credential", "home-path", "email", "ip-address")


def _provenance(patterns: tuple[str, ...] = PATTERNS) -> dict[str, object]:
    return {
        "source": "https://example.test/source",
        "commit": "0" * 40,
        "license": {
            "status": "licensed",
            "identifier": "MIT",
            "text": "SUITE-LICENSE",
        },
        "author": "author",
        "reviewer": "reviewer",
        "redaction": {"patterns": list(patterns), "applied_at": "2026-12-25T00:00:00Z"},
    }


def _session(path: Path, lines: list[dict[str, object]]) -> None:
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\n")


class TestPiSessionConversion(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.fixture = self.root / "fixture"
        self.fixture.mkdir()
        (self.fixture / "app.py").write_text("print('fixture')\n")
        self.provenance = self.root / "provenance.json"
        self.provenance.write_text(json.dumps(_provenance()))

    def test_writes_instruction_fixture_and_hashes(self) -> None:
        source = self.root / "session.jsonl"
        _session(
            source,
            [
                {"type": "session", "id": "s1", "cwd": "/home/alice/project"},
                {"type": "model_change", "model": "example"},
                {
                    "type": "message",
                    "message": {
                        "role": "assistant",
                        "content": [{"type": "text", "text": "ignored"}],
                    },
                },
                {
                    "type": "message",
                    "message": {
                        "role": "user",
                        "content": (
                            "Read /home/alice/project/app.py, email "
                            "alice@example.com, server 192.0.2.10, "
                            "token=secretvalue and continue."
                        ),
                    },
                },
                {
                    "type": "message",
                    "message": {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Second prompt"},
                            {"type": "text", "text": "More detail"},
                        ],
                    },
                },
                {
                    "type": "message",
                    "message": {
                        "role": "user",
                        "content": [{"type": "text", "text": "   "}],
                    },
                },
            ],
        )
        output = self.root / "output"

        metadata = convert_pi_session(source, self.fixture, self.provenance, output)

        prompts = [
            (
                "Read <home-path>/project/app.py, email <email>, server "
                "<ip-address>, token=<credential> and continue."
            ),
            "Second prompt\nMore detail",
        ]
        instruction = (output / "instruction.md").read_text()
        self.assertEqual(instruction, "\n\n".join(prompts) + "\n")
        stored = json.loads((output / "recorded-session.json").read_text())
        self.assertEqual(metadata.model_dump(), stored)
        self.assertEqual(stored["prompt_count"], 2)
        self.assertEqual(stored["source_name"], "session.jsonl")
        self.assertEqual(
            stored["source_sha256"],
            hashlib.sha256(source.read_bytes()).hexdigest(),
        )
        self.assertEqual(
            stored["prompt_order_sha256"],
            hashlib.sha256(json.dumps(prompts).encode()).hexdigest(),
        )
        self.assertEqual(stored["fixture_sha256"], content_hash(self.fixture))
        self.assertEqual(
            (output / "fixture" / "app.py").read_text(),
            "print('fixture')\n",
        )

    def test_cli_writes_the_output(self) -> None:
        source = self.root / "session.jsonl"
        _session(
            source,
            [
                {
                    "type": "message",
                    "message": {"role": "user", "content": "Hello."},
                }
            ],
        )
        output = self.root / "output"
        stdout = io.StringIO()

        with redirect_stdout(stdout):
            result = main(
                [
                    "pi-session",
                    "--session",
                    str(source),
                    "--fixture",
                    str(self.fixture),
                    "--provenance",
                    str(self.provenance),
                    "--output",
                    str(output),
                ]
            )

        self.assertEqual(result, 0)
        self.assertEqual(
            json.loads(stdout.getvalue()),
            {"recorded_session": str(output.resolve())},
        )
        self.assertTrue((output / "instruction.md").is_file())

    def test_redacts_credential_forms(self) -> None:
        source = self.root / "session.jsonl"
        _session(
            source,
            [
                {
                    "type": "message",
                    "message": {
                        "role": "user",
                        "content": (
                            "Use sk-abcdefghijklmnopqrstuvwxyz, "
                            "Authorization: Bearer abcdefghijklmnop, and "
                            "OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwxyz."
                        ),
                    },
                }
            ],
        )
        output = self.root / "output"

        convert_pi_session(source, self.fixture, self.provenance, output)

        instruction = (output / "instruction.md").read_text()
        self.assertNotIn("sk-abcdef", instruction)
        self.assertNotIn("abcdefghijklmnop", instruction)
        self.assertIn("<credential>", instruction)

    def test_redacts_quoted_json_credentials(self) -> None:
        source = self.root / "session.jsonl"
        _session(
            source,
            [
                {
                    "type": "message",
                    "message": {
                        "role": "user",
                        "content": (
                            '{"password": "hunter2", "api_key": "not-a-known-format"}'
                        ),
                    },
                }
            ],
        )
        output = self.root / "output"

        convert_pi_session(source, self.fixture, self.provenance, output)

        instruction = (output / "instruction.md").read_text()
        self.assertEqual(
            instruction,
            '{"password": "<credential>", "api_key": "<credential>"}\n',
        )

    def test_redacts_single_quoted_credentials(self) -> None:
        source = self.root / "session.jsonl"
        _session(
            source,
            [
                {
                    "type": "message",
                    "message": {
                        "role": "user",
                        "content": "config = {'password': 'hunter2'}",
                    },
                }
            ],
        )
        output = self.root / "output"

        convert_pi_session(source, self.fixture, self.provenance, output)

        self.assertEqual(
            (output / "instruction.md").read_text(),
            "config = {'password': '<credential>'}\n",
        )

    def test_redacts_quoted_credentials_with_embedded_quotes(self) -> None:
        source = self.root / "session.jsonl"
        _session(
            source,
            [
                {
                    "type": "message",
                    "message": {
                        "role": "user",
                        "content": (
                            '{"password": "don\'t tell"} '
                            '{"password": "pa\'ss"} '
                            "'secret': 'pa\\'ss'"
                        ),
                    },
                }
            ],
        )
        output = self.root / "output"

        convert_pi_session(source, self.fixture, self.provenance, output)

        self.assertEqual(
            (output / "instruction.md").read_text(),
            '{"password": "<credential>"} '
            '{"password": "<credential>"} '
            "'secret': '<credential>'\n",
        )

    def test_rejects_unmatched_quoted_credentials(self) -> None:
        source = self.root / "session.jsonl"
        _session(
            source,
            [
                {
                    "type": "message",
                    "message": {
                        "role": "user",
                        "content": "config = {'password': \"hunter2\"}",
                    },
                }
            ],
        )
        with self.assertRaisesRegex(PiSessionError, "credential"):
            convert_pi_session(
                source,
                self.fixture,
                self.provenance,
                self.root / "output",
            )

    def test_redacts_ipv4_and_skips_leading_zero_forms(self) -> None:
        source = self.root / "session.jsonl"
        _session(
            source,
            [
                {
                    "type": "message",
                    "message": {
                        "role": "user",
                        "content": "Bind 0.0.0.0, version 1.2.3.4, octal 001.2.3.4.",
                    },
                }
            ],
        )
        output = self.root / "output"

        convert_pi_session(source, self.fixture, self.provenance, output)

        self.assertEqual(
            (output / "instruction.md").read_text(),
            "Bind <ip-address>, version <ip-address>, octal 001.2.3.4.\n",
        )

    def test_rejects_remaining_private_pattern(self) -> None:
        cases = (
            ("credential", "Use token=secretvalue.", "credential"),
            ("home-path", "Read /home/alice/app.py.", "home path"),
            ("email", "Mail alice@example.com.", "email"),
            ("ip-address", "Host is 192.0.2.10.", "IP address"),
        )
        for omitted, prompt, message in cases:
            with self.subTest(omitted=omitted):
                provenance = self.root / f"provenance-{omitted}.json"
                provenance.write_text(
                    json.dumps(
                        _provenance(
                            tuple(pattern for pattern in PATTERNS if pattern != omitted)
                        )
                    )
                )
                source = self.root / f"session-{omitted}.jsonl"
                _session(
                    source,
                    [
                        {
                            "type": "message",
                            "message": {"role": "user", "content": prompt},
                        }
                    ],
                )
                output = self.root / f"output-{omitted}"
                with self.assertRaisesRegex(PiSessionError, message):
                    convert_pi_session(source, self.fixture, provenance, output)
                self.assertFalse(output.exists())

    def test_rejects_malformed_session(self) -> None:
        source = self.root / "bad.jsonl"
        source.write_text("{not json}\n")
        with self.assertRaisesRegex(PiSessionError, "Malformed JSON"):
            convert_pi_session(
                source, self.fixture, self.provenance, self.root / "output"
            )

    def test_rejects_empty_prompt_set(self) -> None:
        source = self.root / "empty.jsonl"
        _session(
            source,
            [
                {
                    "type": "message",
                    "message": {"role": "assistant", "content": "ignored"},
                }
            ],
        )
        with self.assertRaisesRegex(PiSessionError, "no user prompts"):
            convert_pi_session(
                source, self.fixture, self.provenance, self.root / "output"
            )

    def test_rejects_unsupported_content_block(self) -> None:
        source = self.root / "unsupported.jsonl"
        _session(
            source,
            [
                {
                    "type": "message",
                    "message": {
                        "role": "user",
                        "content": [{"type": "image", "data": "x"}],
                    },
                }
            ],
        )
        with self.assertRaisesRegex(PiSessionError, "Unsupported user content block"):
            convert_pi_session(
                source, self.fixture, self.provenance, self.root / "output"
            )

    def test_rejects_missing_fixture(self) -> None:
        source = self.root / "session.jsonl"
        _session(
            source,
            [
                {
                    "type": "message",
                    "message": {"role": "user", "content": "Hello."},
                }
            ],
        )
        with self.assertRaisesRegex(PiSessionError, "Fixture does not exist"):
            convert_pi_session(
                source,
                self.root / "missing",
                self.provenance,
                self.root / "output",
            )

    def test_cli_reports_a_sanitizer_error(self) -> None:
        provenance = self.root / "provenance-email.json"
        provenance.write_text(json.dumps(_provenance(("credential",))))
        source = self.root / "session.jsonl"
        _session(
            source,
            [
                {
                    "type": "message",
                    "message": {
                        "role": "user",
                        "content": "Mail alice@example.com.",
                    },
                }
            ],
        )
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            result = main(
                [
                    "pi-session",
                    "--session",
                    str(source),
                    "--fixture",
                    str(self.fixture),
                    "--provenance",
                    str(provenance),
                    "--output",
                    str(self.root / "output"),
                ]
            )
        self.assertEqual(result, 1)
        self.assertIn("email", stderr.getvalue())
