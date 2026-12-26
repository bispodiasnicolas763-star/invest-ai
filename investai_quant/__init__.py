"""INVEST AI QUANT — biblioteca quantitativa (indicadores, backtest).

Pacote 3 de 5 da arquitetura modular do INVEST AI.

Responsabilidades:
- Indicadores tecnicos puros (SMA, EMA, RSI, ATR, Bollinger)
- Biblioteca de estrategias (cross de medias, reversion RSI, breakout)
- Backtesting deterministico com taxas/slippage reais do modelo
- Metricas de performance (Sharpe, Sortino, drawdown, profit factor...)
- Walk-forward com anti-leakage (treino sempre anterior ao teste)
- Custos e premissas de execucao declaradas (CostModel)

Regras:
- Estrategias sao SUGESTOES de logica; este pacote nao fala com
  investai_risk, simulation nem executa ordens reais.
- Anti-leakage: janelas walk-forward nao se sobrepoe e o teste e
  sempre posterior ao treino; metricas do teste nunca alimentam
  a escolha da estrategia dentro do mesmo relatorio.
- Reprodutibilidade: relatorios carregam config_hash (investai_core.ids).
"""

from investai_quant.backtest import Backtester, BacktestReport, Trade
from investai_quant.bootstrap import BlockBootstrap, BootstrapReport
from investai_quant.costs import CostModel
from investai_quant.indicators import (
    atr,
    bollinger,
    ema,
    rolling_mean,
    rolling_std,
    rsi,
)
from investai_quant.metrics import compute_metrics
from investai_quant.strategies import (
    MovingAverageCross,
    RsiReversion,
    Signal,
    Strategy,
    VolatilityBreakout,
)
from investai_quant.walkforward import (
    WFConfig,
    WalkForwardReport,
    detect_overfitting,
    generate_windows,
    run_walkforward,
)

__all__ = [
    "Backtester",
    "BacktestReport",
    "BlockBootstrap",
    "BootstrapReport",
    "CostModel",
    "MovingAverageCross",
    "RsiReversion",
    "Signal",
    "Strategy",
    "Trade",
    "VolatilityBreakout",
    "WFConfig",
    "WalkForwardReport",
    "atr",
    "bollinger",
    "compute_metrics",
    "detect_overfitting",
    "ema",
    "generate_windows",
    "rolling_mean",
    "rolling_std",
    "rsi",
    "run_walkforward",
]
from investai_quant.portfolio_backtest import (
    PortfolioBacktestReport,
    PortfolioBacktester,
    PortfolioTrade,
)

__all__ += ["PortfolioBacktestReport", "PortfolioBacktester", "PortfolioTrade"]

from investai_quant.lab import (
    StrategyCandidate, StrategyComparison, StrategyExperiment,
    StrategyLab, StrategyNestedExperiment,
)
from investai_quant.validation import (
    circular_block_bootstrap_mean_pvalue,
    holm_adjust,
)

__all__ += [
    "StrategyCandidate", "StrategyComparison", "StrategyExperiment",
    "StrategyLab", "StrategyNestedExperiment",
    "circular_block_bootstrap_mean_pvalue", "holm_adjust",
]
