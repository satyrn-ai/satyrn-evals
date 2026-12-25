import importlib.util
import shutil
import sqlite3
import sys
import types
from pathlib import Path


def _connect():
    return sqlite3.connect("data.db")


def test_all_migrations_are_recorded():
    con = _connect()
    try:
        rows = list(
            con.execute(
                "select name from _sqlite_migrations where migration_set = 'agentclinic' order by id"
            )
        )
    finally:
        con.close()
    assert [row[0] for row in rows] == [
        "add_tickets_status_archived_index",
        "backfill_resolved_at",
        "create_open_tickets_view",
        "add_tickets_note",
    ]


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


class _Database:
    """The minimum database surface that migrations.py uses."""

    def __init__(self, path):
        self.conn = sqlite3.connect(path)


class _ShimMigrations:
    """Offline stand-in for sqlite_utils.Migrations.

    The verifier workspace is read-only and has no network, so the upstream
    `uv run --frozen sqlite-utils migrate` rerun cannot run there. This shim
    loads the project's migration declarations and applies them to a temporary
    copy of data.db with the same pending-migration rule.
    """

    migrations_table = "_sqlite_migrations"

    def __init__(self, name):
        self.name = name
        self._migrations = []

    def __call__(self, *, name=None, transactional=True):
        def register(function):
            migration_name = name or function.__name__
            if any(item.name == migration_name for item in self._migrations):
                raise ValueError(f"Duplicate migration: {migration_name}")
            self._migrations.append(
                types.SimpleNamespace(
                    name=migration_name,
                    function=function,
                    transactional=transactional,
                )
            )
            return function

        return register

    def pending(self, db):
        applied = {row[0] for row in self.applied(db)}
        return [item for item in self._migrations if item.name not in applied]

    def applied(self, db):
        try:
            return list(
                db.conn.execute(
                    "select name, applied_at from _sqlite_migrations "
                    "where migration_set = ? order by rowid",
                    (self.name,),
                )
            )
        except sqlite3.OperationalError:
            return []

    def ensure_migrations_table(self, db):
        db.conn.execute(
            "create table if not exists _sqlite_migrations ("
            "id integer primary key, migration_set text, name text, applied_at text)"
        )

    def apply(self, db):
        self.ensure_migrations_table(db)
        for item in self.pending(db):
            if item.transactional:
                with db.conn:
                    item.function(db)
                    self._record_applied(db, item.name)
            else:
                item.function(db)
                self._record_applied(db, item.name)

    def _record_applied(self, db, name):
        db.conn.execute(
            "insert into _sqlite_migrations (migration_set, name, applied_at) "
            "values (?, ?, '2026-01-03T00:00:00+00:00')",
            (self.name, name),
        )


def _load_migrations(path):
    shim = types.ModuleType("sqlite_utils")
    shim.Migrations = _ShimMigrations
    previous = sys.modules.get("sqlite_utils")
    sys.modules["sqlite_utils"] = shim
    try:
        spec = importlib.util.spec_from_file_location(
            "_satyrn_migrations_under_test", path
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        if previous is None:
            sys.modules.pop("sqlite_utils", None)
        else:
            sys.modules["sqlite_utils"] = previous
    return module.migrations


def test_rerunning_migrations_is_a_noop(tmp_path):
    database = tmp_path / "data.db"
    shutil.copy2("data.db", database)
    migrations = _load_migrations(Path("migrations.py"))
    db = _Database(str(database))
    try:
        before = list(
            db.conn.execute("select id, name from _sqlite_migrations order by id")
        )
        assert migrations.pending(db) == []
        migrations.apply(db)
        after = list(
            db.conn.execute("select id, name from _sqlite_migrations order by id")
        )
    finally:
        db.conn.close()
    assert after == before
