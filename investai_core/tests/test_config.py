"""Testes do investai_core.config — ambientes e invariantes de seguranca."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import config.settings as settings
from investai_core.config import AppConfig
from investai_core.errors import ConfigError


class TestAppConfig(unittest.TestCase):
    def test_defaults_from_settings(self):
        cfg = AppConfig.load(environ={})
        self.assertEqual(cfg.mode, "SIMULATION")
        self.assertEqual(cfg.app_name, settings.APP_NAME)
        self.assertEqual(cfg.home, Path("memory"))
        self.assertEqual(cfg.database_path, Path("memory/invest.db"))
        self.assertEqual(cfg.log_level, "INFO")

    def test_risk_limits_come_only_from_settings(self):
        """Variavel de ambiente nao altera limites de risco (I4)."""
        cfg = AppConfig.load(environ={
            "INVEST_AI_HOME": "/tmp/outro",
            "INVEST_AI_LOG_LEVEL": "DEBUG",
        })
        self.assertEqual(
            cfg.max_daily_loss_percent, settings.MAX_DAILY_LOSS_PERCENT
        )
        self.assertEqual(
            cfg.max_trade_risk_percent, settings.MAX_TRADE_RISK_PERCENT
        )
        self.assertEqual(
            cfg.max_exposure_percent, settings.MAX_EXPOSURE_PERCENT
        )
        self.assertEqual(cfg.atr_period, settings.ATR_PERIOD)
        self.assertEqual(
            cfg.atr_stop_multiplier, settings.ATR_STOP_MULTIPLIER
        )

    def test_real_mode_is_rejected(self):
        """Execucao real permanentemente desativada: ConfigError."""
        with self.assertRaises(ConfigError) as ctx:
            AppConfig.load(environ={"INVEST_AI_MODE": "REAL"})
        self.assertIn("permanentemente desativada", str(ctx.exception))

    def test_any_unknown_mode_is_rejected(self):
        for mode in ("LIVE", "PAPER", "", "simulation "):
            if mode.strip().upper() == "SIMULATION":
                continue
            with self.assertRaises(ConfigError):
                AppConfig.load(environ={"INVEST_AI_MODE": mode})

    def test_mode_is_case_insensitive_simulation(self):
        cfg = AppConfig.load(environ={"INVEST_AI_MODE": "simulation"})
        self.assertEqual(cfg.mode, "SIMULATION")

    def test_invalid_log_level(self):
        with self.assertRaises(ConfigError):
            AppConfig.load(environ={"INVEST_AI_LOG_LEVEL": "CHUVA"})

    def test_home_override_moves_database(self):
        cfg = AppConfig.load(environ={"INVEST_AI_HOME": "/tmp/invest_home"})
        self.assertEqual(cfg.home, Path("/tmp/invest_home"))
        self.assertEqual(
            cfg.database_path, Path("/tmp/invest_home/invest.db")
        )
        self.assertEqual(
            cfg.resolve("risk_audit.db"),
            Path("/tmp/invest_home/risk_audit.db"),
        )

    def test_config_is_immutable(self):
        cfg = AppConfig.load(environ={})
        with self.assertRaises(Exception):
            cfg.mode = "OUTRO"


if __name__ == "__main__":
    unittest.main(verbosity=2)
