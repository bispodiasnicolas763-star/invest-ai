"""Crash/restart nos pontos intermediarios do fechamento simulado."""

import os
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from simulation.engine import SimulationEngine


class TestSimulationCloseCrashRecovery(unittest.TestCase):
    def _run_crash_case(self, crash_stage, exit_code):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / f"close-crash-{crash_stage}.db"
            engine = SimulationEngine(
                database_path=db_path, initial_balance=1000.0,
                account_name="CLOSE_CRASH", fee_rate=0.001,
                slippage_rate=0.0005,
            )
            authorization = engine.risk_manager.issue_authorization(
                asset="BTCUSDT", side="LONG", entry=100.0,
                stop=99.0, quantity=1.0,
            )
            position = engine.open_position(
                "BTCUSDT", "LONG", 1.0, 100.0,
                stop_price=99.0, authorization=authorization,
            )
            cash_before = engine.get_account()["cash_balance"]

            child = f"""
import os
from contextlib import contextmanager
from simulation.engine import SimulationEngine
engine = SimulationEngine(
    database_path={str(db_path)!r}, initial_balance=1000.0,
    account_name="CLOSE_CRASH", fee_rate=0.001, slippage_rate=0.0005,
)
class CrashProxy:
    def __init__(self, connection): self.connection = connection
    def execute(self, sql, parameters=()):
        cursor = self.connection.execute(sql, parameters)
        normalized = " ".join(sql.upper().split())
        stage = {crash_stage!r}
        if stage == "after_cash" and normalized.startswith("UPDATE SIM_ACCOUNTS SET CASH_BALANCE = CASH_BALANCE +"):
            os._exit({exit_code})
        if stage == "after_position" and normalized.startswith("UPDATE SIM_POSITIONS SET STATUS = 'CLOSED'"):
            os._exit({exit_code})
        return cursor
    def __getattr__(self, name): return getattr(self.connection, name)
original_connect = engine._connect
@contextmanager
def crash_connect():
    with original_connect() as connection:
        yield CrashProxy(connection)
engine._connect = crash_connect
engine.close_position({position['id']}, 110.0)
os._exit({exit_code + 1})
"""
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT)
            result = subprocess.run(
                [sys.executable, "-c", child], cwd=str(ROOT), env=env,
                capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, exit_code, result.stderr)

            reopened = SimulationEngine(
                database_path=db_path, initial_balance=1000.0,
                account_name="CLOSE_CRASH", fee_rate=0.001,
                slippage_rate=0.0005,
            )
            recovered = reopened.get_position(position["id"])
            self.assertEqual(recovered["status"], "OPEN")
            self.assertAlmostEqual(
                reopened.get_account()["cash_balance"], cash_before
            )
            with closing(sqlite3.connect(db_path)) as con:
                events = con.execute(
                    "SELECT action FROM sim_events ORDER BY id"
                ).fetchall()
                integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
            self.assertEqual([row[0] for row in events], ["OPEN"])
            self.assertEqual(integrity, "ok")
            audit = reopened.audit_state()
            self.assertTrue(audit["ok"], audit["violations"])

    def test_crash_after_cash_update_rolls_back_entire_close(self):
        self._run_crash_case("after_cash", 81)

    def test_crash_after_position_update_rolls_back_entire_close(self):
        self._run_crash_case("after_position", 82)


if __name__ == "__main__":
    unittest.main(verbosity=2)
