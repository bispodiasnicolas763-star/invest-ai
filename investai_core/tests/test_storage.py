"""Testes do investai_core.storage — banco, transacoes e migrations."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.errors import StorageError
from investai_core.storage import Database, MigrationRunner


class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "sub" / "core.db"
        self.db = Database(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_creates_parent_directories(self):
        self.assertTrue(self.db_path.parent.is_dir())

    def test_commit_and_read(self):
        with self.db.connect() as con:
            con.execute(
                "CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL)"
            )
            con.execute("INSERT INTO t (v) VALUES ('ok')")
        with self.db.connect() as con:
            row = con.execute("SELECT v FROM t").fetchone()
        self.assertEqual(row["v"], "ok")

    def test_rollback_on_exception(self):
        # Cria a tabela em passo separado (commit); o bloco com falha
        # faz apenas DML, que e revertido pelo rollback.
        with self.db.connect() as con:
            con.execute(
                "CREATE TABLE t2 (id INTEGER PRIMARY KEY, v TEXT)"
            )
        with self.assertRaises(RuntimeError):
            with self.db.connect() as con:
                con.execute("INSERT INTO t2 (v) VALUES ('x')")
                raise RuntimeError("falha do chamador")
        with self.db.connect() as con:
            rows = con.execute("SELECT COUNT(*) FROM t2").fetchone()
        self.assertEqual(rows[0], 0)

    def test_foreign_keys_enabled(self):
        with self.db.connect() as con:
            row = con.execute("PRAGMA foreign_keys").fetchone()
        self.assertEqual(row[0], 1)


class TestMigrations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.db = Database(root / "core.db")
        self.migrations = root / "migrations"
        self.migrations.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, name, sql):
        (self.migrations / name).write_text(sql, encoding="utf-8")

    def test_apply_and_idempotent(self):
        self._write(
            "0001_init.sql",
            "CREATE TABLE IF NOT EXISTS alpha "
            "(id INTEGER PRIMARY KEY, v TEXT);",
        )
        runner = MigrationRunner(self.db, self.migrations)
        self.assertEqual(runner.migrate(), ["0001_init"])
        # segunda execucao: nada pendente
        self.assertEqual(runner.migrate(), [])

    def test_order_is_sorted_by_version(self):
        self._write("0002_b.sql", "CREATE TABLE IF NOT EXISTS b (id);")
        self._write("0001_a.sql", "CREATE TABLE IF NOT EXISTS a (id);")
        runner = MigrationRunner(self.db, self.migrations)
        self.assertEqual(runner.migrate(), ["0001_a", "0002_b"])

    def test_checksum_change_is_rejected(self):
        self._write(
            "0001_init.sql", "CREATE TABLE IF NOT EXISTS a (id);"
        )
        MigrationRunner(self.db, self.migrations).migrate()
        # alterar migracao aplicada = erro (protege historico)
        self._write(
            "0001_init.sql", "CREATE TABLE IF NOT EXISTS a (id, extra);"
        )
        with self.assertRaises(StorageError) as ctx:
            MigrationRunner(self.db, self.migrations).migrate()
        self.assertIn("alterada", str(ctx.exception))

    def test_broken_sql_raises_storage_error(self):
        self._write("0001_bad.sql", "IS NAO E SQL;")
        with self.assertRaises(StorageError):
            MigrationRunner(self.db, self.migrations).migrate()

    def test_missing_dir_raises(self):
        with self.assertRaises(StorageError):
            MigrationRunner(
                self.db, Path(self.tmp.name) / "nao_existe"
            ).migrate()

    def test_empty_dir_raises(self):
        with self.assertRaises(StorageError):
            MigrationRunner(self.db, self.migrations).migrate()

    def test_new_migration_applies_incrementally(self):
        self._write(
            "0001_init.sql", "CREATE TABLE IF NOT EXISTS a (id);"
        )
        runner = MigrationRunner(self.db, self.migrations)
        runner.migrate()
        self._write(
            "0002_next.sql", "CREATE TABLE IF NOT EXISTS b (id);"
        )
        self.assertEqual(runner.migrate(), ["0002_next"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
