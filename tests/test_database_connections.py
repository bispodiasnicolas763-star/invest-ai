"""Testes do fechamento explicito das conexoes SQLite do legado."""

from contextlib import closing

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import database


class TestLegacyDatabaseConnectionLifecycle(unittest.TestCase):
    def test_connection_is_closed_after_context_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "legacy.db"
            connection = None
            with patch.object(database, "DB_PATH", target):
                with database.connect() as db:
                    connection = db
                    db.execute("CREATE TABLE sample (value INTEGER)")
                    db.execute("INSERT INTO sample VALUES (1)")
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")

    def test_exception_rolls_back_and_closes(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "legacy.db"
            connection = None
            with patch.object(database, "DB_PATH", target):
                with self.assertRaises(RuntimeError):
                    with database.connect() as db:
                        connection = db
                        db.execute("CREATE TABLE sample (value INTEGER)")
                        db.execute("INSERT INTO sample VALUES (1)")
                        raise RuntimeError("rollback")
                with self.assertRaises(sqlite3.ProgrammingError):
                    connection.execute("SELECT 1")
                with closing(sqlite3.connect(target)) as check:
                    # DDL may survive SQLite transaction semantics; inserted
                    # row must not be committed.
                    row = check.execute(
                        "SELECT name FROM sqlite_master "
                        "WHERE type='table' AND name='sample'"
                    ).fetchone()
                    if row:
                        self.assertEqual(
                            check.execute("SELECT COUNT(*) FROM sample").fetchone()[0],
                            0,
                        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
