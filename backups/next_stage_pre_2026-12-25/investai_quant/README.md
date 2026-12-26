# INVEST AI QUANT — biblioteca quantitativa

Camada quantitativa do INVEST AI. Estratégias produzem sinais; este pacote não autoriza operações nem acessa o motor de execução.

## Capacidades

| Módulo | Responsabilidade |
|---|---|
| `indicators.py` | SMA, EMA, RSI, ATR e Bollinger, com validação estrita de entradas e overflow |
| `strategies.py` | Cruzamento de médias, reversão RSI e breakout; SHORT é opção explícita e desativada por padrão |
| `backtest.py` | Backtest determinístico LONG/SHORT, stop intrabar conservador, gaps, custos e mark-to-market |
| `metrics.py` | Sharpe, Sortino, drawdown, CAGR, profit factor, win rate e expectancy com validação numérica |
| `walkforward.py` | Janelas contíguas sem lacunas ou sobreposição, com treino anterior ao teste |
| `bootstrap.py` | Block bootstrap histórico reproduzível, distribuição terminal, VaR/CVaR empíricos e drawdown |
| `costs.py` | Taxas e slippage com premissas explícitas |

## Uso essencial

```python
from investai_quant import BlockBootstrap, Backtester, CostModel

report = Backtester(CostModel(), initial_cash=10_000).run(
    strategy, bars, symbol="BTCUSDT", timeframe="1h", stop_percent=2.0
)

# Retornos simples por período, em decimal (0.01 = +1%).
bootstrap = BlockBootstrap().run(
    historical_returns, simulations=2_000, horizon=252,
    block_size=5, seed=42,
)
print(bootstrap.value_at_risk_percent)
print(bootstrap.conditional_value_at_risk_percent)
```

O bootstrap reamostra retornos observados. Não é previsão, não prova edge e não substitui validação fora da amostra. O backtest SHORT usa colateral 1:1; não representa futuros, margem alavancada, borrow/funding, liquidação, microestrutura ou execução de corretora.

## Instalação e testes

Runtime baseado na biblioteca padrão do Python. Na raiz do repositório:

```bash
python -m pytest investai_quant/tests -q
```
