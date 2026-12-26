"""Crash recovery do Risk Gate durante abertura de posicao simulada."""

import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from simulation.engine import SimulationEngine


class TestSimulationCrashRecovery(unittest.TestCase):
    def test_crash_after_position_insert_rolls_back_nonce_cash_position_and_event(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "simulation-crash.db"
            # Inicializa a conta e os schemas antes do processo adversarial.
            engine = SimulationEngine(
                database_path=str(db_path), initial_balance=1000.0,
                account_name="CRASH_TEST",
            )
            authorization = engine.risk_manager.issue_authorization(
                asset="BTCUSDT", side="LONG", entry=100.0,
                stop=99.0, quantity=1.0,
            )
            nonce = authorization.nonce

            child = f"""
import os
from contextlib import contextmanager
from simulation.engine import SimulationEngine

engine = SimulationEngine(
    database_path={str(db_path)!r}, initial_balance=1000.0,
    account_name="CRASH_TEST",
)
authorization = engine.risk_manager.issue_authorization(
    asset="BTCUSDT", side="LONG", entry=100.0,
    stop=99.0, quantity=1.0,
)

class CrashProxy:
    def __init__(self, connection):
        self.connection = connection
    def execute(self, sql, parameters=()):
        cursor = self.connection.execute(sql, parameters)
        normalized = " ".join(sql.upper().split())
        if "INSERT INTO SIM_POSITIONS" in normalized:
            os._exit(74)  # nonce + caixa + posicao ja alterados, evento ainda nao
        return cursor
    def __getattr__(self, name):
        return getattr(self.connection, name)

original_connect = engine._connect
@contextmanager
def crash_connect():
    with original_connect() as connection:
        yield CrashProxy(connection)
engine._connect = crash_connect
engine.open_position(
    "BTCUSDT", "LONG", 1.0, 100.0,
    stop_price=99.0, authorization=authorization,
)
os._exit(75)
"""
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)
            result = subprocess.run(
                [sys.executable, "-c", child], cwd=str(ROOT), env=env,
                capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, 74, result.stderr)

            reopened = SimulationEngine(
                database_path=str(db_path), initial_balance=1000.0,
                account_name="CRASH_TEST",
            )
            account = reopened.get_account()
            self.assertAlmostEqual(account["cash_balance"], 1000.0)
            self.assertEqual(reopened.list_open_positions(), [])
            with closing(sqlite3.connect(db_path)) as con:
                nonce_count = con.execute(
                    "SELECT COUNT(*) FROM sim_authorization_usage WHERE nonce=?",
                    (nonce,),
                ).fetchone()[0]
                event_count = con.execute(
                    "SELECT COUNT(*) FROM sim_events"
                ).fetchone()[0]
                integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
            self.assertEqual(nonce_count, 0)
            self.assertEqual(event_count, 0)
            self.assertEqual(integrity, "ok")


if __name__ == "__main__":
    unittest.main(verbosity=2)
