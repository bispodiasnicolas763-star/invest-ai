import unittest
from unittest.mock import patch

from core.orchestrator import CentralOrchestrator


class FakeSimulationEngine:
    def __init__(self, daily_pnl=0.0, max_exposure_pct=20.0):
        self.daily_pnl = daily_pnl
        self.max_exposure_pct = max_exposure_pct
        self.fee_rate = 0.001
        self.slippage_rate = 0.0005

    def get_account(self):
        return {
            "initial_balance": 1000.0,
            "cash_balance": 1000.0,
            "reserved_exposure": 0.0,
        }

    def get_daily_realized_pnl(self):
        return self.daily_pnl

    def get_open_risk_estimate(self):
        return 0.0


class TestOrchestratorRisk(unittest.TestCase):

    def run_analysis(self, daily_pnl=0.0, max_exposure_pct=20.0):
        engine = FakeSimulationEngine(
            daily_pnl=daily_pnl,
            max_exposure_pct=max_exposure_pct,
        )

        orchestrator = CentralOrchestrator(
            assets=["BTCUSDT"],
            simulation_engine=engine,
        )

        orchestrator.register_decision = lambda asset, decision, analysis: (
            setattr(self, "saved_analysis", analysis) or 1
        )

        with patch(
            "core.orchestrator.engine.fetch_candles",
            return_value=[{"close": 100.0}],
        ), patch(
            "core.orchestrator.engine.save_candles",
            return_value=1,
        ), patch.object(
            orchestrator,
            "get_closed_prices",
            return_value=([100.0] * 25, 123456, 1.0),
        ), patch.object(
            orchestrator,
            "get_closed_candles",
            return_value=(
                [
                    {
                        "open": 100.0,
                        "high": 102.0,
                        "low": 98.0,
                        "close": 100.0,
                    }
                    for _ in range(20)
                ],
                123456,
                1.0,
            ),
        ), patch(
            "core.orchestrator.engine.AverageTrueRange.calculate",
            return_value=2.0,
        ):
            orchestrator.market_analyzer.analyze = lambda prices: {
                "preco": 100.0,
                "rsi": 50.0,
                "volatilidade_percentual": 1.0,
            }

            orchestrator.strategy_lab.evaluate = lambda prices: {
                "sinal": "POSSIVEL_ALTA",
                "regime": "ALTA",
            }

            result = orchestrator.analyze_asset("BTCUSDT")

        return orchestrator, result

    def test_approved_opportunity_is_risk_assessed(self):
        orchestrator, result = self.run_analysis()

        assessment = result["risk_assessment"]

        self.assertEqual(
            assessment["status"],
            "APROVADO_PARA_SIMULACAO",
        )
        self.assertGreater(
            assessment["quantidade_calculada"],
            0,
        )
        self.assertFalse(result["elegivel_para_simulacao"])
        self.assertEqual(result["execution"], "DISABLED")
        self.assertEqual(
            self.saved_analysis["risk_assessment"]["status"],
            "APROVADO_PARA_SIMULACAO",
        )

    def test_daily_loss_blocks_opportunity(self):
        _, result = self.run_analysis(daily_pnl=-10.0)

        self.assertEqual(
            result["risk_assessment"]["status"],
            "BLOQUEADO",
        )
        self.assertEqual(
            result["risk_assessment"]["reason"],
            "LIMITE_DIARIO_ATINGIDO",
        )
        self.assertFalse(result["elegivel_para_simulacao"])

    def test_risk_exposure_never_exceeds_simulator_limit(self):
        orchestrator, _ = self.run_analysis(
            max_exposure_pct=5.0,
        )

        self.assertLessEqual(
            orchestrator.risk_manager.max_exposure_pct,
            5.0,
        )

    def test_execution_remains_disabled(self):
        _, result = self.run_analysis()

        self.assertEqual(result["execution"], "DISABLED")
        self.assertFalse(result["elegivel_para_simulacao"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
