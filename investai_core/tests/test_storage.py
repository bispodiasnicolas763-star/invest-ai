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

    def test_executescript_commits_multiple_statements(self):
        self.db.executescript(
            "CREATE TABLE one (value TEXT);"
            "INSERT INTO one (value) VALUES ('ready');"
        )
        with self.db.connect() as con:
            value = con.execute("SELECT value FROM one").fetchone()[0]
        self.assertEqual(value, "ready")

    def test_sqlite_errors_are_wrapped_and_connection_closes(self):
        with self.assertRaises(StorageError):
            with self.db.connect() as con:
                con.execute("SELECT * FROM missing_table")

    def test_verified_backup_and_restore(self):
        with self.db.connect() as con:
            con.execute("CREATE TABLE ledger (id INTEGER PRIMARY KEY, value TEXT)")
            con.execute("INSERT INTO ledger (value) VALUES ('snapshot')")
        backup_path = Path(self.tmp.name) / "backups" / "core.snapshot.db"
        self.assertEqual(self.db.backup_to(backup_path), backup_path)

        with Database(backup_path).connect() as con:
            row = con.execute("SELECT value FROM ledger").fetchone()
            self.assertEqual(row[0], "snapshot")
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")

        restored = Database(Path(self.tmp.name) / "restored" / "core.db")
        self.assertEqual(restored.restore_from(backup_path), restored.path)
        with restored.connect() as con:
            self.assertEqual(
                con.execute("SELECT value FROM ledger").fetchone()[0],
                "snapshot",
            )

    def test_backup_does_not_overwrite_without_explicit_permission(self):
        with self.db.connect() as con:
            con.execute("CREATE TABLE original (id INTEGER)")
        target = Path(self.tmp.name) / "target.db"
        existing = Database(target)
        with existing.connect() as con:
            con.execute("CREATE TABLE keep_me (id INTEGER)")
        with self.assertRaises(StorageError):
            self.db.backup_to(target)
        self.db.backup_to(target, overwrite=True)
        with existing.connect() as con:
            self.assertIsNotNone(con.execute(
                "SELECT name FROM sqlite_master WHERE name = 'original'"
            ).fetchone())
            self.assertIsNone(con.execute(
                "SELECT name FROM sqlite_master WHERE name = 'keep_me'"
            ).fetchone())

    def test_backup_rejects_same_or_missing_source(self):
        with self.assertRaises(StorageError):
            self.db.backup_to(self.db.path)
        with self.assertRaises(StorageError):
            Database(Path(self.tmp.name) / "missing.db").backup_to(
                Path(self.tmp.name) / "backup.db"
            )
        with self.assertRaises(StorageError):
            self.db.backup_to(Path(self.tmp.name) / "x.db", overwrite=1)

    def test_backup_rejects_foreign_key_corruption_and_cleans_temp(self):
        import sqlite3

        with self.db.connect() as con:
            con.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
            con.execute("CREATE TABLE child (parent_id INTEGER REFERENCES parent(id))")
        # Cria deliberadamente uma violacao com o enforcement desligado.
        raw = sqlite3.connect(self.db.path)
        raw.execute("PRAGMA foreign_keys = OFF")
        raw.execute("INSERT INTO child (parent_id) VALUES (999)")
        raw.commit()
        raw.close()
        target = Path(self.tmp.name) / "bad-fk.db"
        with self.assertRaisesRegex(StorageError, "chave estrangeira"):
            self.db.backup_to(target)
        self.assertFalse(target.exists())
        self.assertEqual(list(target.parent.glob(".bad-fk.db.*.tmp")), [])

    def test_backup_of_non_sqlite_file_is_wrapped_and_cleaned(self):
        invalid = Path(self.tmp.name) / "not-a-db.sqlite"
        invalid.write_text("not sqlite", encoding="utf-8")
        target = Path(self.tmp.name) / "invalid-copy.db"
        with self.assertRaises(StorageError):
            Database(invalid).backup_to(target)
        self.assertFalse(target.exists())
        self.assertEqual(list(target.parent.glob(".invalid-copy.db.*.tmp")), [])

    def test_backup_publication_failure_cleans_temporary_file(self):
        with self.db.connect() as con:
            con.execute("CREATE TABLE data (value INTEGER)")
        target_directory = Path(self.tmp.name) / "destination-directory"
        target_directory.mkdir()
        with self.assertRaises(StorageError):
            self.db.backup_to(target_directory, overwrite=True)
        self.assertEqual(list(target_directory.parent.glob(".destination-directory.*.tmp")), [])

    def test_backup_exclusive_reservation_race_does_not_overwrite_target(self):
        import os
        from unittest.mock import patch
        import investai_core.storage as storage_mod

        with self.db.connect() as con:
            con.execute("CREATE TABLE data (value INTEGER)")
        target = Path(self.tmp.name) / "race.db"
        target_payload = b"created by competing publisher"
        real_open = os.open

        def competing_creator(path, flags, mode=0o777):
            if Path(path) == target and flags & os.O_EXCL:
                target.write_bytes(target_payload)
            return real_open(path, flags, mode)

        # Simula outro publicador vencendo a corrida imediatamente antes da
        # reserva O_EXCL desta chamada.
        with patch.object(storage_mod.os, "open", side_effect=competing_creator):
            with self.assertRaisesRegex(StorageError, "Destino ja existe"):
                self.db.backup_to(target)

        self.assertEqual(target.read_bytes(), target_payload)
        self.assertEqual(list(Path(self.tmp.name).glob(".race.db.*.tmp")), [])

    def test_backup_publication_failure_removes_only_own_reservation(self):
        from unittest.mock import patch
        import investai_core.storage as storage_mod

        with self.db.connect() as con:
            con.execute("CREATE TABLE data (value INTEGER)")
        target = Path(self.tmp.name) / "publish-failure.db"
        with patch.object(
            storage_mod.os, "replace", side_effect=OSError("rename failed")
        ):
            with self.assertRaisesRegex(StorageError, "Nao foi possivel publicar"):
                self.db.backup_to(target)
        self.assertFalse(target.exists())
        self.assertEqual(
            list(Path(self.tmp.name).glob(".publish-failure.db.*.tmp")), []
        )

    def test_two_concurrent_backups_cannot_overwrite_same_destination(self):
        from concurrent.futures import ThreadPoolExecutor

        sources = []
        for name in ("first", "second"):
            database = Database(Path(self.tmp.name) / f"{name}.db")
            with database.connect() as con:
                con.execute("CREATE TABLE marker (value TEXT NOT NULL)")
                con.execute("INSERT INTO marker (value) VALUES (?)", (name,))
            sources.append(database)

        target = Path(self.tmp.name) / "concurrent-backup.db"

        def publish(database):
            try:
                database.backup_to(target)
                return "published"
            except StorageError:
                return "blocked"

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(publish, sources))

        self.assertEqual(sorted(results), ["blocked", "published"])
        with Database(target).connect() as con:
            value = con.execute("SELECT value FROM marker").fetchone()[0]
            self.assertIn(value, {"first", "second"})
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_backup_cleanup_preserves_replacement_of_our_reservation(self):
        from unittest.mock import patch
        import investai_core.storage as storage_mod

        with self.db.connect() as con:
            con.execute("CREATE TABLE data (value INTEGER)")
        target = Path(self.tmp.name) / "reservation-replaced.db"
        competitor_payload = b"another process replaced the reservation"

        def replace_reservation_with_competitor(_temporary, destination):
            destination = Path(destination)
            destination.unlink()
            destination.write_bytes(competitor_payload)
            raise OSError("simulated publication race")

        with patch.object(
            storage_mod.os, "replace", side_effect=replace_reservation_with_competitor
        ):
            with self.assertRaisesRegex(StorageError, "Nao foi possivel publicar"):
                self.db.backup_to(target)

        self.assertEqual(target.read_bytes(), competitor_payload)
        self.assertEqual(
            list(Path(self.tmp.name).glob(".reservation-replaced.db.*.tmp")), []
        )

    def test_backup_reservation_uses_exclusive_create_without_hard_links(self):
        import os
        from unittest.mock import patch
        import investai_core.storage as storage_mod

        with self.db.connect() as con:
            con.execute("CREATE TABLE data (value INTEGER)")
        target = Path(self.tmp.name) / "portable.db"
        real_open = os.open
        observed_flags = []

        def recording_open(path, flags, mode=0o777):
            if Path(path) == target:
                observed_flags.append(flags)
            return real_open(path, flags, mode)

        with patch.object(storage_mod.os, "open", side_effect=recording_open):
            # Simula exatamente a plataforma em que os.link nao existe.
            with patch.object(storage_mod.os, "link", None, create=True):
                self.assertEqual(self.db.backup_to(target), target)
        self.assertEqual(len(observed_flags), 1)
        self.assertTrue(observed_flags[0] & os.O_CREAT)
        self.assertTrue(observed_flags[0] & os.O_EXCL)
        with Database(target).connect() as con:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")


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


    def test_concurrent_migrations_are_serialized(self):
        from concurrent.futures import ThreadPoolExecutor

        self._write(
            "0001_init.sql",
            "CREATE TABLE IF NOT EXISTS concurrent_table (id INTEGER);"
            "INSERT INTO concurrent_table (id) VALUES (1);",
        )

        def run_once():
            return MigrationRunner(self.db, self.migrations).migrate()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: run_once(), range(2)))

        self.assertEqual(sorted(len(item) for item in results), [0, 1])
        with self.db.connect() as con:
            count = con.execute(
                "SELECT COUNT(*) FROM concurrent_table"
            ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_failed_migration_rolls_back_all_statements(self):
        self._write(
            "0001_bad.sql",
            "CREATE TABLE should_rollback (id INTEGER);\n"
            "INSERT INTO should_rollback (id) VALUES (1);\n"
            "THIS IS NOT VALID SQL;\n",
        )
        with self.assertRaises(StorageError):
            MigrationRunner(self.db, self.migrations).migrate()
        with self.db.connect() as con:
            row = con.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name = 'should_rollback'"
            ).fetchone()
        self.assertIsNone(row)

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

    def test_pending_lists_sorted_migrations_and_then_empty(self):
        self._write("0002_b.sql", "CREATE TABLE IF NOT EXISTS b (id);")
        self._write("0001_a.sql", "CREATE TABLE IF NOT EXISTS a (id);")
        runner = MigrationRunner(self.db, self.migrations)
        pending = runner.pending()
        self.assertEqual([item[1] for item in pending], ["0001_a", "0002_b"])
        self.assertEqual(runner.migrate(), ["0001_a", "0002_b"])
        self.assertEqual(runner.pending(), [])

    def test_pending_detects_changed_applied_migration(self):
        self._write("0001_a.sql", "CREATE TABLE IF NOT EXISTS a (id);")
        runner = MigrationRunner(self.db, self.migrations)
        runner.migrate()
        self._write("0001_a.sql", "CREATE TABLE IF NOT EXISTS a (id, extra);")
        with self.assertRaises(StorageError):
            runner.pending()

    def test_sql_parser_handles_trigger_semicolons_and_final_statement(self):
        sql = (
            "CREATE TABLE source (value TEXT);\n"
            "CREATE TABLE audit (value TEXT);\n"
            "CREATE TRIGGER source_audit AFTER INSERT ON source BEGIN "
            "INSERT INTO audit VALUES (NEW.value || ';'); END;\n"
            "INSERT INTO source VALUES ('committed')"
        )
        self._write("0001_trigger.sql", sql)
        self.assertEqual(
            MigrationRunner(self.db, self.migrations).migrate(),
            ["0001_trigger"],
        )
        with self.db.connect() as con:
            rows = con.execute("SELECT value FROM audit").fetchall()
        self.assertEqual([row[0] for row in rows], ["committed;"])

    def test_incomplete_sql_is_rejected(self):
        self._write("0001_incomplete.sql", "CREATE TABLE broken (")
        with self.assertRaises(StorageError):
            MigrationRunner(self.db, self.migrations).migrate()


if __name__ == "__main__":
    unittest.main(verbosity=2)
