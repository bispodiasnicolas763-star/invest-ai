"""Contrato DATA -> QUANT -> RISK: dados reais do pipeline encadeado.

Fluxo exercitado de verdade (sem rede, sem execucao real):
  DataService (fonte sintetica) -> barras validadas
  -> Backtester + estrategia QUANT -> metricas
  -> dimensionamento RISK (RiskAuthorizationService) -> abertura
  SIMULADA com Risk Gate real do legado.
"""

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from investai_core.storage import Database
from investai_data.candles import CandleStore
from investai_data.service import DataService
from investai_data.service import default_registry
from investai_quant.backtest import Backtester
from investai_quant.indicators import ema, rsi
from investai_quant.strategies import MovingAverageCross
from investai_risk.authorization import RiskAuthorizationService
from investai_risk.exposure import ExposureCalculator
from investai_risk.sizing import atr_position_size
from simulation.engine import SimulationEngine

END = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


class TestDataQuantRiskContract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.service = DataService(
            registry=default_registry(),
            store=CandleStore(Database(root / "candles.db")),
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_fetch_backtest_sizing_open_full_flow(self):
        # 1) DATA: coleta sintetica validada + persistida
        result = self.service.fetch(
            "synthetic", "BTCUSDT", "1h",
            limit=120, end_time=END,
        )
        self.assertEqual(result.accepted, 120)
        self.assertEqual(result.stats["rejected"], 0)
        self.assertTrue(result.stats["simulated"])
        self.assertEqual(result.stats["persisted"], 120)
        bars = list(result.bars)
        self.assertEqual(len(bars), 120)

        # cache legivel (sem rede)
        cached = self.service.cached("BTCUSDT", "1h")
        self.assertEqual(len(cached), 120)

        # 2) QUANT: backtest da estrategia
        strategy = MovingAverageCross(fast=5, slow=20)
        report = Backtester(initial_cash=10_000.0).run(
            strategy, bars, symbol="BTCUSDT", timeframe="1h",
            stop_percent=2.0,
        )
        self.assertEqual(len(report.config_hash), 64)
        self.assertIn("sharpe", report.metrics)
        self.assertEqual(
            len(report.equity_curve), len(bars)
        )

        # 3) RISK: dimensionamento com o preco do ultimo candle
        entry = bars[-1].close
        sizing = atr_position_size(
            balance=10_000.0,
            risk_percent=0.5,
            entry_price=entry,
            stop_price=entry * 0.99,
            max_notional_percent=15.0,  # exposicao <= 15%
        )
        self.assertGreater(sizing["quantity"], 0)
        self.assertLessEqual(sizing["notional"], 1500.0)

        # 4) RISK: abertura SIMULADA com Risk Gate real
        engine = SimulationEngine(
            database_path=str(
                Path(self.tmp.name) / "sim.db"
            ),
            initial_balance=10_000.0,
            account_name="CONTRATO",
        )
        risk_service = RiskAuthorizationService(engine=engine)
        position_id = risk_service.authorize_and_open(
            "BTCUSDT",
            "LONG",
            sizing["quantity"],
            entry,
            entry * 0.99,
        )
        self.assertTrue(position_id)

        # 5) exposicao reflete a posicao aberta
        exposure = ExposureCalculator(engine).report()
        self.assertEqual(exposure.position_count, 1)
        self.assertGreater(exposure.total_exposure, 0)
        self.assertIn("BTCUSDT", exposure.symbols)

    def test_indicators_feed_both_backtest_and_risk(self):
        """Indicadores QUANT alimentam decisao e o gate aprova."""
        result = self.service.fetch(
            "synthetic", "BTCUSDT", "1h",
            limit=60, end_time=END,
        )
        bars = list(result.bars)
        closes = [bar.close for bar in bars]
        highs = [bar.high for bar in bars]
        lows = [bar.low for bar in bars]

        fast = ema(closes, 5)
        slow = ema(closes, 20)
        rsi_values = rsi(closes, 14)
        self.assertIsNotNone(fast[-1])
        self.assertIsNotNone(slow[-1])
        self.assertIsNotNone(rsi_values[-1])

        # entrada coerente com o sinal: preco atual e stop 1% abaixo
        entry = closes[-1]
        stop = entry * 0.99
        engine = SimulationEngine(
            database_path=str(Path(self.tmp.name) / "sim2.db"),
            initial_balance=10_000.0,
            account_name="IND",
        )
        service = RiskAuthorizationService(engine=engine)
        # quantidade pequena (0.01) — dentro de todos os limites
        service.authorize_and_open(
            "BTCUSDT", "LONG", 0.01, entry, stop
        )
        positions = engine.list_open_positions()
        self.assertEqual(len(positions), 1)
        self.assertEqual(positions[0]["asset"], "BTCUSDT")

        # sanity: ATR do QUANT tambem e utilizavel nos mesmos dados
        from investai_quant.indicators import atr

        atr_values = atr(highs, lows, closes, 14)
        self.assertGreater(atr_values[-1], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
