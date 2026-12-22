import unittest
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from simulation.engine import SimulationEngine


class TestSimulationDailyPnL(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp.name) / "daily.db")

        self.engine = SimulationEngine(
            database_path=self.db_path,
            initial_balance=1000,
            account_name="account_a",
        )

        self.today = datetime.now(timezone.utc)

    def tearDown(self):
        self.temp.cleanup()

    def insert_closed(self, net_pnl, closed_at, account_id=None):
        account_id = account_id or self.engine.account_id

        with self.engine._connect() as db:
            db.execute("""
                INSERT INTO sim_positions (
                    account_id, asset, side, quantity,
                    entry_price, entry_notional, entry_fee,
                    opened_at, status, closed_at,
                    exit_price, gross_pnl, net_pnl
                ) VALUES (?, 'TEST', 'LONG', 1,
                          100, 100, 0, ?, 'CLOSED',
                          ?, 100, ?, ?)
            """, (
                account_id,
                closed_at,
                closed_at,
                net_pnl,
                net_pnl,
            ))

    def test_sums_current_utc_day(self):
        today = self.today.isoformat()
        yesterday = (
            self.today.replace(hour=0, minute=0, second=0, microsecond=0)
            .timestamp() - 1
        )
        yesterday = datetime.fromtimestamp(
            yesterday, timezone.utc
        ).isoformat()

        self.insert_closed(-5.0, today)
        self.insert_closed(2.0, today)
        self.insert_closed(-10.0, yesterday)

        result = self.engine.get_daily_realized_pnl(self.today)

        self.assertAlmostEqual(result, -3.0)

    def test_account_isolation(self):
        other = SimulationEngine(
            database_path=self.db_path,
            initial_balance=1000,
            account_name="account_b",
        )

        self.insert_closed(-7.0, self.today.isoformat(), other.account_id)

        self.assertAlmostEqual(
            self.engine.get_daily_realized_pnl(self.today), 0.0
        )
        self.assertAlmostEqual(
            other.get_daily_realized_pnl(self.today), -7.0
        )

    def test_rejects_naive_datetime(self):
        with self.assertRaises(ValueError):
            self.engine.get_daily_realized_pnl(datetime.now())

    def test_rejects_non_datetime(self):
        with self.assertRaises(ValueError):
            self.engine.get_daily_realized_pnl("2026-12-20")


if __name__ == "__main__":
    unittest.main(verbosity=2)
