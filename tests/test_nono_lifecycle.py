"""Tests for the macOS supervisor lifecycle status reader and wait."""

from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import override
from unittest.mock import patch

from satyrn_evals.nono.lifecycle import (
    LifecycleError,
    LifecycleStatus,
    SupervisorIdentity,
    finish_lifecycle,
    read_lifecycle_status,
)
from satyrn_evals.runtime.json import JsonValue

_QUERY = "satyrn_evals.nono.lifecycle._query_supervisor"


def _identity(
    pid: int = 4321,
    unique_id: int = 99,
    start_sec: int = 1000,
    start_usec: int = 2000,
) -> SupervisorIdentity:
    return SupervisorIdentity(
        pid=pid,
        unique_id=unique_id,
        start_sec=start_sec,
        start_usec=start_usec,
    )


_SUPERVISOR: dict[str, object] = {
    "pid": 4321,
    "unique_id": 99,
    "start_sec": 1000,
    "start_usec": 2000,
}


def _document(
    state: object = "succeeded",
    *,
    version: object = 1,
    supervisor: object = None,
    error: object = None,
) -> dict[str, object]:
    return {
        "version": version,
        "execution_id": "execution",
        "state": state,
        "supervisor": dict(_SUPERVISOR) if supervisor is None else supervisor,
        "child": None,
        "error": error,
    }


def _query_error(_pid: int) -> None:
    raise OSError("proc_pidinfo failed")


class LifecycleStatusTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.status_path = self.root / "status.json"

    def _read(self, document: object) -> LifecycleStatus:
        self.status_path.write_text(json.dumps(document))
        return read_lifecycle_status(self.status_path)

    def test_reads_every_valid_state(self) -> None:
        expected = {
            "starting": None,
            "running": None,
            "cleaning": None,
            "succeeded": None,
            "failed": "cleanup failed",
        }
        for state, error in expected.items():
            with self.subTest(state=state):
                status = self._read(_document(state, error=error))
                self.assertEqual(status.state, state)
                self.assertEqual(status.supervisor, _identity())
                self.assertEqual(status.error, error)

    def test_rejects_malformed_json(self) -> None:
        self.status_path.write_text("{not json")
        with self.assertRaises(LifecycleError) as context:
            read_lifecycle_status(self.status_path)
        self.assertIn("status", str(context.exception).lower())

    def test_rejects_a_non_object_document(self) -> None:
        for document in ([], "status", 12):
            with self.subTest(document=document), self.assertRaises(LifecycleError):
                self._read(document)

    def test_rejects_missing_fields(self) -> None:
        for field in ("version", "state", "supervisor"):
            with self.subTest(field=field):
                document = _document()
                del document[field]
                with self.assertRaises(LifecycleError):
                    self._read(document)
        for field in ("pid", "unique_id", "start_sec", "start_usec"):
            with self.subTest(identity_field=field):
                supervisor = dict(_SUPERVISOR)
                del supervisor[field]
                with self.assertRaises(LifecycleError):
                    self._read(_document(supervisor=supervisor))

    def test_rejects_another_version(self) -> None:
        with self.assertRaises(LifecycleError):
            self._read(_document(version=2))

    def test_rejects_an_unknown_state(self) -> None:
        with self.assertRaises(LifecycleError):
            self._read(_document("paused"))

    def test_rejects_invalid_identity_types(self) -> None:
        for field in ("pid", "unique_id", "start_sec", "start_usec"):
            for value in ("4321", True, 1.5, None):
                with self.subTest(field=field, value=value):
                    supervisor = dict(_SUPERVISOR)
                    supervisor[field] = value
                    with self.assertRaises(LifecycleError):
                        self._read(_document(supervisor=supervisor))


class FinishLifecycleTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.status_path = Path(self.temporary.name) / "status.json"

    def _write(self, state: str, error: str | None = None) -> None:
        self.status_path.write_text(json.dumps(_document(state, error=error)))

    def _assert_claimed(self) -> None:
        with self.assertRaises(FileExistsError):
            os.open(self.status_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)

    async def test_missing_status_without_worker_result_claims_and_succeeds(
        self,
    ) -> None:
        await finish_lifecycle(self.status_path, None)
        self.assertTrue(self.status_path.exists())
        self._assert_claimed()

    async def test_error_stage_results_keep_the_primary_error(self) -> None:
        for stage in ("proxy", "sandbox"):
            with self.subTest(stage=stage):
                result: dict[str, JsonValue] = {
                    "error_stage": stage,
                    "error": "denied",
                }
                status_path = self.status_path.with_name(f"{stage}.json")
                await finish_lifecycle(status_path, result)
                self.assertTrue(status_path.exists())
                self.assertEqual(result, {"error_stage": stage, "error": "denied"})

    async def test_normal_worker_result_without_status_reports_the_supervisor(
        self,
    ) -> None:
        with self.assertRaises(LifecycleError) as context:
            await finish_lifecycle(self.status_path, {"exit_code": 0})
        message = str(context.exception).lower()
        self.assertIn("supervisor", message)
        self.assertIn("status", message)
        self.assertTrue(self.status_path.exists())
        self._assert_claimed()

    async def test_terminal_success_finishes_without_a_liveness_query(self) -> None:
        self._write("succeeded")
        with patch(_QUERY) as query:
            await finish_lifecycle(self.status_path, None)
        query.assert_not_called()

    async def test_terminal_failure_includes_the_supervisor_error(self) -> None:
        self._write("failed", error="leftover descendants")
        with patch(_QUERY) as query, self.assertRaises(LifecycleError) as context:
            await finish_lifecycle(self.status_path, None)
        query.assert_not_called()
        self.assertIn("leftover descendants", str(context.exception))

    async def test_terminal_failure_without_error_still_fails(self) -> None:
        self._write("failed")
        with patch(_QUERY) as query, self.assertRaises(LifecycleError) as context:
            await finish_lifecycle(self.status_path, None)
        query.assert_not_called()
        self.assertIn("failed", str(context.exception).lower())

    async def test_nonfinal_state_waits_while_the_supervisor_is_alive(self) -> None:
        for state in ("starting", "running", "cleaning"):
            with self.subTest(state=state):
                self._write(state)
                with (
                    patch(_QUERY, return_value=(_identity(), False)) as query,
                    self.assertRaises(LifecycleError) as context,
                ):
                    await finish_lifecycle(self.status_path, None, timeout_seconds=0.02)
                self.assertGreaterEqual(query.call_count, 1)
                self.assertIn("final state", str(context.exception))

    async def test_unsafe_supervisor_liveness_records_a_dead_supervisor(self) -> None:
        cases: list[
            tuple[str, Callable[[int], tuple[SupervisorIdentity, bool] | None]]
        ] = [
            ("unique_id", lambda _pid: (_identity(unique_id=100), False)),
            ("start_sec", lambda _pid: (_identity(start_sec=1001), False)),
            ("start_usec", lambda _pid: (_identity(start_usec=2001), False)),
            ("zombie", lambda _pid: (_identity(), True)),
            ("absent", lambda _pid: None),
            ("query_error", _query_error),
        ]
        for name, query in cases:
            with self.subTest(case=name):
                self._write("running")
                with (
                    patch(_QUERY, side_effect=query),
                    self.assertRaises(LifecycleError) as context,
                ):
                    await finish_lifecycle(self.status_path, None, timeout_seconds=30.0)
                self.assertIn("supervisor is not alive", str(context.exception).lower())

    async def test_late_success_during_a_liveness_query_wins(self) -> None:
        self._write("cleaning")

        def publish(_pid: int) -> None:
            self._write("succeeded")

        started = time.monotonic()
        with patch(_QUERY, side_effect=publish):
            await finish_lifecycle(self.status_path, None, timeout_seconds=30.0)
        self.assertLess(time.monotonic() - started, 5.0)

    async def test_late_failure_during_a_liveness_query_keeps_its_error(self) -> None:
        self._write("cleaning")

        def publish(_pid: int) -> None:
            self._write("failed", error="supervisor cleanup failed")

        with (
            patch(_QUERY, side_effect=publish),
            self.assertRaises(LifecycleError) as context,
        ):
            await finish_lifecycle(self.status_path, None, timeout_seconds=30.0)
        self.assertIn("supervisor cleanup failed", str(context.exception))

    async def test_lost_status_during_a_liveness_query_is_a_dead_supervisor(
        self,
    ) -> None:
        for case in ("nonfinal", "missing", "malformed"):
            with self.subTest(case=case):
                self._write("cleaning")

                def lose(_pid: int, case: str = case) -> None:
                    if case == "missing":
                        self.status_path.unlink()
                    elif case == "malformed":
                        self.status_path.write_text("{not json")

                with (
                    patch(_QUERY, side_effect=lose),
                    self.assertRaises(LifecycleError) as context,
                ):
                    await finish_lifecycle(self.status_path, None, timeout_seconds=30.0)
                self.assertIn("supervisor is not alive", str(context.exception).lower())

    async def test_malformed_status_records_a_cleanup_error(self) -> None:
        self.status_path.write_text("{}")
        with patch(_QUERY) as query, self.assertRaises(LifecycleError):
            await finish_lifecycle(self.status_path, None)
        query.assert_not_called()
