"""Acceptance checks for the data.db schema and migrations."""

import ast
import sqlite3

from grader_tests._contract import WORKSPACE_PATH

MIGRATION_NAMES = [
    "add_tickets_status_archived_index",
    "backfill_resolved_at",
    "create_open_tickets_view",
    "add_tickets_note",
]


def _connect():
    return sqlite3.connect(
        f"file:{WORKSPACE_PATH / 'data.db'}?mode=ro", uri=True
    )


def test_all_migrations_are_recorded():
    con = _connect()
    try:
        rows = list(
            con.execute(
                "select name from _sqlite_migrations "
                "where migration_set = 'agentclinic' order by id"
            )
        )
    finally:
        con.close()
    assert [row[0] for row in rows] == MIGRATION_NAMES


def test_index_exists():
    con = _connect()
    try:
        names = {
            row[0]
            for row in con.execute(
                "select name from sqlite_master where type = 'index'"
            )
        }
    finally:
        con.close()
    assert "idx_tickets_status_archived" in names


def test_resolved_at_is_backfilled():
    con = _connect()
    try:
        rows = list(
            con.execute("select resolved_at from tickets where status = 'resolved'")
        )
    finally:
        con.close()
    assert rows and all(row[0] == "2026-01-03T00:00:00" for row in rows)


def test_open_tickets_view():
    con = _connect()
    try:
        rows = list(con.execute("select id, status, archived_at from open_tickets"))
    finally:
        con.close()
    assert all(status == "open" and archived is None for _, status, archived in rows)


def test_note_column():
    con = _connect()
    try:
        columns = [row[1] for row in con.execute("pragma table_info(tickets)")]
    finally:
        con.close()
    assert "note" in columns


def _declared_migrations():
    source = WORKSPACE_PATH / "migrations.py"
    if not source.is_file():
        return []
    tree = ast.parse(source.read_text(encoding="utf-8"))
    names = []
    for statement in tree.body:
        if not isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in statement.decorator_list:
            if isinstance(decorator, ast.Call):
                function = decorator.func
                name = (
                    function.id
                    if isinstance(function, ast.Name)
                    else function.attr
                    if isinstance(function, ast.Attribute)
                    else None
                )
                if name == "migrations":
                    names.append(statement.name)
    return names


def test_rerunning_migrations_is_a_noop():
    assert _declared_migrations() == MIGRATION_NAMES
    con = _connect()
    try:
        rows = [
            row[0]
            for row in con.execute(
                "select name from _sqlite_migrations "
                "where migration_set = 'agentclinic' order by id"
            )
        ]
    finally:
        con.close()
    assert rows == MIGRATION_NAMES
    assert len(rows) == len(set(rows))
