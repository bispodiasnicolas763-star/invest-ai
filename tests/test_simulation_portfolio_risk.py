"""Enforcement transacional dos limites de carteira no SimulationEngine."""

import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path

from investai_risk.portfolio import PortfolioLimits
from simulation.engine import RiskAuthorizationError, SimulationEngine, SimulationError


class TestSimulationPortfolioRisk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "portfolio-risk.db"
        self.limits = PortfolioLimits(
            max_open_positions=5,
            max_concentration_percent=100.0,
            max_open_risk_percent=2.0,
            max_by_asset_class_percent={"CRYPTO": 40.0, "ETF": 100.0},
        )
        self.metadata = {
            "BTCUSDT": {"asset_class": "CRYPTO"},
            "IVVB11": {"asset_class": "ETF"},
        }
        self.engine = SimulationEngine(
            database_path=self.db,
            initial_balance=2000.0,
            account_name="portfolio",
            fee_rate=0.0,
            slippage_rate=0.0,
            max_exposure_pct=100.0,
            portfolio_limits=self.limits,
            portfolio_metadata_by_symbol=self.metadata,
        )

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def open_authorized(engine, asset, quantity, price=100.0, stop=99.0):
        authorization = engine.risk_manager.issue_authorization(
            asset=asset, side="LONG", entry=price, stop=stop,
            quantity=quantity,
        )
        position = engine.open_position(
            asset, "LONG", quantity, price, stop_price=stop,
            authorization=authorization,
        )
        return position, authorization

    def test_group_limit_is_enforced_inside_open_transaction(self):
        self.open_authorized(self.engine, "IVVB11", 1.0)
        authorization = self.engine.risk_manager.issue_authorization(
            asset="BTCUSDT", side="LONG", entry=100.0,
            stop=99.0, quantity=1.0,
        )
        with self.assertRaisesRegex(RiskAuthorizationError, "CONCENTRACAO_ASSET_CLASS"):
            self.engine.open_position(
                "BTCUSDT", "LONG", 1.0, 100.0,
                stop_price=99.0, authorization=authorization,
            )
        with closing(sqlite3.connect(self.db)) as con:
            nonce_used = con.execute(
                "SELECT COUNT(*) FROM sim_authorization_usage WHERE nonce=?",
                (authorization.nonce,),
            ).fetchone()[0]
            positions = con.execute(
                "SELECT COUNT(*) FROM sim_positions WHERE account_id=? AND status='OPEN'",
                (self.engine.account_id,),
            ).fetchone()[0]
        self.assertEqual(nonce_used, 0)
        self.assertEqual(positions, 1)

    def test_policy_is_restored_after_restart_without_runtime_reconfiguration(self):
        self.assertTrue(self.engine.portfolio_risk_enabled)
        restarted = SimulationEngine(
            database_path=self.db,
            initial_balance=2000.0,
            account_name="portfolio",
            fee_rate=0.0,
            slippage_rate=0.0,
            max_exposure_pct=100.0,
        )
        self.assertTrue(restarted.portfolio_risk_enabled)
        self.open_authorized(restarted, "IVVB11", 1.0)
        with self.assertRaises(RiskAuthorizationError):
            self.open_authorized(restarted, "BTCUSDT", 1.0)

    def test_policy_change_requires_explicit_migration(self):
        changed = PortfolioLimits(
            max_open_positions=5,
            max_concentration_percent=100.0,
            max_open_risk_percent=2.0,
            max_by_asset_class_percent={"CRYPTO": 75.0, "ETF": 100.0},
        )
        with self.assertRaisesRegex(SimulationError, "diverge"):
            SimulationEngine(
                database_path=self.db,
                initial_balance=2000.0,
                account_name="portfolio",
                fee_rate=0.0,
                slippage_rate=0.0,
                max_exposure_pct=100.0,
                portfolio_limits=changed,
                portfolio_metadata_by_symbol=self.metadata,
            )

    def test_persisted_policy_hash_is_verified_on_restart(self):
        with closing(sqlite3.connect(self.db)) as con:
            con.execute(
                "UPDATE sim_portfolio_risk_policy SET config_hash='tampered' WHERE account_id=?",
                (self.engine.account_id,),
            )
            con.commit()
        with self.assertRaisesRegex(SimulationError, "Hash da politica"):
            SimulationEngine(
                database_path=self.db,
                initial_balance=2000.0,
                account_name="portfolio",
                fee_rate=0.0,
                slippage_rate=0.0,
                max_exposure_pct=100.0,
            )

    def test_missing_group_metadata_fails_closed(self):
        authorization = self.engine.risk_manager.issue_authorization(
            asset="DOGEUSDT", side="LONG", entry=100.0,
            stop=99.0, quantity=1.0,
        )
        with self.assertRaisesRegex(RiskAuthorizationError, "METADADO_AUSENTE"):
            self.engine.open_position(
                "DOGEUSDT", "LONG", 1.0, 100.0,
                stop_price=99.0, authorization=authorization,
            )


    def test_read_only_snapshot_contains_atomic_positions_equity_and_policy(self):
        snapshot = self.engine.get_portfolio_risk_snapshot()
        self.assertEqual(snapshot["schema_version"], "1.0")
        self.assertEqual(snapshot["account_id"], str(self.engine.account_id))
        self.assertEqual(snapshot["equity"], 2000.0)
        self.assertEqual(snapshot["open_positions"], [])
        with closing(sqlite3.connect(self.db)) as con:
            expected_hash = con.execute(
                "SELECT config_hash FROM sim_portfolio_risk_policy WHERE account_id=?",
                (self.engine.account_id,),
            ).fetchone()[0]
        self.assertEqual(snapshot["portfolio_policy"]["config_hash"], expected_hash)
        self.assertEqual(snapshot["execution"], "DISABLED")

    def test_read_only_snapshot_reflects_open_positions(self):
        self.open_authorized(self.engine, "IVVB11", 1.0)
        snapshot = self.engine.get_portfolio_risk_snapshot()
        self.assertEqual(len(snapshot["open_positions"]), 1)
        self.assertEqual(snapshot["open_positions"][0]["asset"], "IVVB11")
        self.assertAlmostEqual(snapshot["open_exposure"], 100.0)
        self.assertAlmostEqual(snapshot["equity"], 2000.0)

    def test_audit_state_reconciles_open_and_closed_positions(self):
        position, _ = self.open_authorized(self.engine, "IVVB11", 1.0)
        opened = self.engine.audit_state()
        self.assertTrue(opened["ok"], opened["violations"])
        self.assertAlmostEqual(opened["cash_balance"], opened["expected_cash_balance"])
        self.engine.close_position(position["id"], 110.0)
        closed = self.engine.audit_state()
        self.assertTrue(closed["ok"], closed["violations"])
        self.assertEqual(closed["open_positions"], 0)
        self.assertEqual(closed["closed_positions"], 1)
        self.assertEqual(closed["event_count"], 2)

    def test_audit_detects_cash_drift_without_mutating_state(self):
        self.open_authorized(self.engine, "IVVB11", 1.0)
        with closing(sqlite3.connect(self.db)) as con:
            con.execute(
                "UPDATE sim_accounts SET cash_balance=cash_balance-7 WHERE id=?",
                (self.engine.account_id,),
            )
            con.commit()
        before = self.engine.get_account()["cash_balance"]
        report = self.engine.audit_state()
        after = self.engine.get_account()["cash_balance"]
        self.assertFalse(report["ok"])
        self.assertTrue(any("CASH_RECONCILIATION" in item for item in report["violations"]))
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main(verbosity=2)
