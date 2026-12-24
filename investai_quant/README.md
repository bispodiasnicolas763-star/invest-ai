# INVEST AI QUANT — biblioteca quantitativa

Pacote 3 de 5 da arquitetura modular do INVEST AI.

## O que é

| Módulo | Responsabilidade |
|---|---|
| `indicators.py` | SMA, EMA, RSI (Wilder), ATR (Wilder), Bollinger — puros, com warmup `None` |
| `strategies.py` | `MovingAverageCross`, `RsiReversion`, `VolatilityBreakout` → `Signal` |
| `backtest.py` | `Backtester` determinístico: stop intrabar conservador (gap executa na abertura), taxas/slippage, mark-to-market, relatório com `config_hash` |
| `metrics.py` | Sharpe, Sortino, max drawdown, CAGR, profit factor, win rate, expectancy… |
| `walkforward.py` | Janelas treino→teste contíguas e não sobrepostas; `detect_overfitting` (W1–W3) |
| `costs.py` | `CostModel` (taxa 0.1%, slippage 0.05% — mesmas premissas do motor legado) |

O QUANT **sugere lógica**; não fala com risco/execução e não autoriza nada.

## Instalação

**Dependências: NENHUMA externa.**

```bash
# Termux (Android)
pkg install python
cd ~/invest-ai
python -m pytest investai_quant/tests -v
```

## Interfaces de integração

```python
from investai_quant import (
    MovingAverageCross, RsiReversion, VolatilityBreakout,
    Backtester, CostModel, compute_metrics,
    WFConfig, run_walkforward, generate_windows,
    atr, ema, rsi, bollinger,
)

bars = [...]                      # vindo de investai_data (Bar)
signal = MovingAverageCross(5, 20).evaluate(bars)   # Signal(action, strength, reason)
report = Backtester(CostModel(), initial_cash=10_000).run(
    MovingAverageCross(5, 20), bars,
    symbol="BTCUSDT", timeframe="1h", stop_percent=2.0,
)
report.metrics["sharpe"]; report.config_hash        # reprodutibilidade (I7)
wf = run_walkforward(strategy, bars, WFConfig(train_bars=200, test_bars=50))
wf.warnings                                           # W1/W2/W3 de overfitting
```

## Anti-leakage (declarado e testado)

1. `train_end == test_start` (teste começa onde o treino termina).
2. Treino sempre **anterior** ao teste.
3. `step_bars > test_bars` rejeitado (criaria lacunas).
4. Métricas de teste só são reportadas — nunca retroalimentam escolhas.

## Limitações

- Custos do backtest são do **QUANT** (`CostModel`); o `SimulationEngine`
  legado mantém os próprios (0.001/0.0005) — sem duplicação de código,
  apenas valores padrão alinhados e documentados.
- Sem suporte a vendas a descoberto no backtest (só `LONG` + saída).

## Testes

```bash
python -m pytest investai_quant/tests -v   # 89 testes
```
