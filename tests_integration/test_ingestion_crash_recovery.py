"""Teste de crash real do processo durante a transacao de ingestao SQLite."""

import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from investai_core.storage import Database
from investai_data.candles import CandleStore
from investai_data.ingest import IncrementalIngestor
from investai_data.service import DataService, default_registry


class TestIngestionCrashRecovery(unittest.TestCase):
    def test_process_exit_during_migration_rolls_back_schema_and_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "migration-crash.db"
            migrations = Path(tmp) / "migrations"
            migrations.mkdir()
            (migrations / "001_crash.sql").write_text(
                "CREATE TABLE crash_marker (id INTEGER PRIMARY KEY); "
                "INSERT INTO crash_marker(id) VALUES (1);",
                encoding="utf-8",
            )
            child = f"""
import os
from investai_core.storage import Database, MigrationRunner
original = MigrationRunner._execute_script_in_transaction

def crash_after_ddl(connection, sql):
    original(connection, sql)
    os._exit(72)

MigrationRunner._execute_script_in_transaction = staticmethod(crash_after_ddl)
MigrationRunner(Database({str(db_path)!r}), migrations_dir={str(migrations)!r}).migrate()
os._exit(73)
"""
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)
            result = subprocess.run(
                [sys.executable, "-c", child], cwd=str(ROOT), env=env,
                capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, 72, result.stderr)
            with closing(sqlite3.connect(db_path)) as con:
                tables = {row[0] for row in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )}
                integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
            self.assertNotIn("crash_marker", tables)
            self.assertNotIn("schema_migrations", tables)
            self.assertEqual(integrity, "ok")

    def test_process_exit_after_candle_insert_rolls_back_checkpoint_and_candles(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "crash.db"
            # Inicializa schema fora do processo que sera encerrado.
            store = CandleStore(Database(db_path))
            service = DataService(default_registry(), store)
            IncrementalIngestor(service)

            child = r'''
import os
from datetime import datetime, timezone
from investai_core.storage import Database
from investai_data.candles import CandleStore
from investai_data.ingest import IncrementalIngestor
from investai_data.service import DataService, default_registry

store = CandleStore(Database(r"''' + str(db_path) + r'''"))
service = DataService(default_registry(), store)
ingestor = IncrementalIngestor(service)
original = store.save_in_connection

def crash_after_insert(connection, bars, source=""):
    original(connection, bars, source)
    os._exit(71)  # termina sem sair do context manager/commit

store.save_in_connection = crash_after_insert
ingestor.sync(
    "synthetic", "BTCUSDT", "1h", limit=20,
    end_time=datetime(2026, 12, 22, 12, tzinfo=timezone.utc),
)
os._exit(72)  # nao deveria chegar aqui
'''
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)
            result = subprocess.run(
                [sys.executable, "-c", child], cwd=str(ROOT), env=env,
                capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, 71, result.stderr)

            # Reabre em outro processo/conexao: nem candles nem checkpoint
            # podem sobreviver parcialmente ao crash antes do COMMIT.
            reopened = CandleStore(Database(db_path))
            ingestor = IncrementalIngestor(
                DataService(default_registry(), reopened)
            )
            self.assertEqual(reopened.count("BTCUSDT"), 0)
            self.assertIsNone(
                ingestor.checkpoint("synthetic", "BTCUSDT", "1h")
            )
            with closing(sqlite3.connect(db_path)) as con:
                integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
            self.assertEqual(integrity, "ok")


if __name__ == "__main__":
    unittest.main(verbosity=2)
