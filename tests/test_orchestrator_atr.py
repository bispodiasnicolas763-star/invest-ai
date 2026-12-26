import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, contextmanager
from pathlib import Path
from unittest.mock import patch, Mock

from core.orchestrator import CentralOrchestrator


class TestOrchestratorATR(unittest.TestCase):

    def setUp(self):
        self.orchestrator = CentralOrchestrator(
            assets=["BTCUSDT"]
        )

        self.orchestrator.market_analyzer = Mock()
        self.orchestrator.strategy_lab = Mock()
        self.orchestrator.decision_engine = Mock()

        self.orchestrator.market_analyzer.analyze.return_value = {
            "preco": 100.0,
            "rsi": 50.0,
            "volatilidade_percentual": 0.5,
        }

        self.orchestrator.strategy_lab.evaluate.return_value = {
            "sinal": "POSSIVEL_ALTA",
            "regime": "ALTA",
        }

        self.prices = [100.0] * 20

        self.candles = [
            {
                "open": 100.0,
                "high": 101.0,
                "low": 99.0,
                "close": 100.0,
            }
            for _ in range(15)
        ]

    def run_analysis(self, direction):
        self.orchestrator.decision_engine.evaluate.return_value = {
            "direcao": direction,
            "pontuacao": 80,
            "status": "APROVADA",
            "motivos": [],
        }

        with patch(
            "core.orchestrator.engine.fetch_candles",
            return_value=self.candles,
        ), patch(
            "core.orchestrator.engine.save_candles",
            return_value=15,
        ), patch.object(
            self.orchestrator,
            "get_closed_prices",
            return_value=(self.prices, 1000, 1.0),
        ), patch.object(
            self.orchestrator,
            "get_closed_candles",
            return_value=(self.candles, 1000, 1.0),
        ), patch.object(
            self.orchestrator,
            "register_decision",
            return_value=77,
        ) as register:

            result = self.orchestrator.analyze_asset("BTCUSDT")

        return result, register

    def test_buy_generates_long_stop(self):
        result, register = self.run_analysis("COMPRA")

        self.assertAlmostEqual(result["atr"], 2.0)
        self.assertAlmostEqual(result["stop_inicial"], 96.0)

        self.assertEqual(
            result["risk_status"],
            "STOP_DEFINIDO_RISCO_NAO_AVALIADO",
        )

        self.assertFalse(result["elegivel_para_simulacao"])
        self.assertEqual(result["execution"], "DISABLED")

        record = register.call_args.args[2]
        self.assertAlmostEqual(record["stop_inicial"], 96.0)

    def test_sell_generates_short_stop(self):
        result, register = self.run_analysis("VENDA")

        self.assertAlmostEqual(result["atr"], 2.0)
        self.assertAlmostEqual(result["stop_inicial"], 104.0)

        self.assertEqual(
            result["risk_status"],
            "STOP_DEFINIDO_RISCO_NAO_AVALIADO",
        )

        self.assertFalse(result["elegivel_para_simulacao"])
        self.assertEqual(result["execution"], "DISABLED")

        record = register.call_args.args[2]
        self.assertAlmostEqual(record["stop_inicial"], 104.0)

    def test_wait_does_not_generate_stop(self):
        result, register = self.run_analysis("AGUARDAR")

        self.assertAlmostEqual(result["atr"], 2.0)
        self.assertIsNone(result["stop_inicial"])

        self.assertEqual(
            result["risk_status"],
            "NAO_APLICAVEL_SEM_DIRECAO",
        )

        self.assertFalse(result["elegivel_para_simulacao"])
        self.assertEqual(result["execution"], "DISABLED")

    def test_directional_stop_is_persisted_in_sqlite(self):
        decision = {
            "direcao": "COMPRA",
            "pontuacao": 80,
            "status": "APROVADA",
            "motivos": [],
        }

        analysis = {
            "atr": 2.0,
            "atr_period": 14,
            "atr_stop_multiplier": 2.0,
            "stop_inicial": 96.0,
            "risk_status": "STOP_DEFINIDO_RISCO_NAO_AVALIADO",
            "execution": "DISABLED",
        }

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"

            with closing(sqlite3.connect(database)) as db:
                with db:
                    db.execute("""
                        CREATE TABLE decisions (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            asset TEXT NOT NULL,
                            action TEXT NOT NULL,
                            reason TEXT,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        )
                    """)

            @contextmanager
            def temporary_connect():
                connection = sqlite3.connect(database)
                try:
                    with connection:
                        yield connection
                finally:
                    connection.close()

            with patch(
                "core.orchestrator.engine.connect",
                side_effect=temporary_connect,
            ):
                record_id = self.orchestrator.register_decision(
                    "BTCUSDT",
                    decision,
                    analysis,
                )

            with closing(sqlite3.connect(database)) as db:
                row = db.execute(
                    "SELECT reason FROM decisions WHERE id = ?",
                    (record_id,),
                ).fetchone()

            saved = json.loads(row[0])

            self.assertEqual(
                saved["analise"]["stop_inicial"],
                96.0,
            )

            self.assertEqual(
                saved["risk_status"],
                "STOP_DEFINIDO_RISCO_NAO_AVALIADO",
            )

            self.assertEqual(
                saved["execution"],
                "DISABLED",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
