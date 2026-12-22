import unittest
from unittest.mock import patch

from core.orchestrator import CentralOrchestrator


class TestCentralOrchestrator(unittest.TestCase):

    def setUp(self):
        self.orchestrator = CentralOrchestrator(
            assets=["BTCUSDT", "ETHUSDT"]
        )

    def test_initialization(self):
        self.assertEqual(
            self.orchestrator.assets,
            ["BTCUSDT", "ETHUSDT"]
        )

    def test_invalid_interval(self):
        with self.assertRaises(ValueError):
            CentralOrchestrator(interval="invalid")

    def test_insufficient_candles(self):
        with self.assertRaises(ValueError):
            CentralOrchestrator(candle_limit=10)

    @patch.object(CentralOrchestrator, "initialize_system")
    @patch.object(CentralOrchestrator, "analyze_asset")
    def test_successful_scan(self, mock_analyze, mock_initialize):
        mock_analyze.side_effect = [
            {"ativo": "BTCUSDT", "execution": "DISABLED"},
            {"ativo": "ETHUSDT", "execution": "DISABLED"},
        ]

        report = self.orchestrator.run_once()

        mock_initialize.assert_called_once()
        self.assertEqual(len(report["resultados"]), 2)
        self.assertEqual(len(report["erros"]), 0)
        self.assertEqual(report["execucao_real"], "DISABLED")

    @patch.object(CentralOrchestrator, "initialize_system")
    @patch.object(CentralOrchestrator, "analyze_asset")
    def test_error_isolation(self, mock_analyze, mock_initialize):
        mock_analyze.side_effect = [
            {"ativo": "BTCUSDT"},
            RuntimeError("Falha simulada"),
        ]

        report = self.orchestrator.run_once()

        self.assertEqual(len(report["resultados"]), 1)
        self.assertEqual(len(report["erros"]), 1)
        self.assertEqual(report["erros"][0]["ativo"], "ETHUSDT")

    @patch.object(CentralOrchestrator, "initialize_system")
    @patch.object(CentralOrchestrator, "analyze_asset")
    def test_execution_remains_disabled(
        self, mock_analyze, mock_initialize
    ):
        mock_analyze.return_value = {
            "ativo": "BTCUSDT",
            "execution": "DISABLED",
            "elegivel_para_simulacao": False,
        }

        report = self.orchestrator.run_once()

        self.assertEqual(report["execucao_real"], "DISABLED")
        self.assertFalse(
            report["resultados"][0]["elegivel_para_simulacao"]
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
