# INVEST AI QUANT — biblioteca quantitativa

Camada quantitativa do INVEST AI. Estratégias produzem sinais; este pacote não autoriza operações nem acessa o motor de execução.

## Capacidades

| Módulo | Responsabilidade |
|---|---|
| `indicators.py` | SMA, EMA, RSI, ATR e Bollinger, com validação estrita de entradas e overflow |
| `strategies.py` | Cruzamento de médias, reversão RSI e breakout; SHORT é opção explícita e desativada por padrão |
| `backtest.py` | Backtest determinístico LONG/SHORT, stop intrabar conservador, gaps, custos e mark-to-market |
| `metrics.py` | Sharpe, Sortino, drawdown, CAGR, profit factor, win rate e expectancy com validação numérica |
| `walkforward.py` | Janelas cronológicas OOS não sobrepostas, com purge/embargo configuráveis e hashes do protocolo |
| `validation.py` | Circular block bootstrap exploratório e ajuste de Holm para controle do erro familiar |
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

## Backtest multiativo com caixa compartilhado

`PortfolioBacktester` recebe um dicionario `simbolo -> Strategy` e outro
`simbolo -> lista[Bar]`. As series precisam usar o mesmo timeframe, mas podem
ter timestamps assincronos. O motor usa caixa compartilhado, reserva de
colateral 1:1 para SHORT, limite de percentual por posicao, teto de exposicao bruta agregada, limite de numero
de posicoes, prioridade deterministica por forca do sinal e stop por ativo.

```python
from investai_quant import PortfolioBacktester

report = PortfolioBacktester(
    initial_cash=10_000,
    max_position_pct=20,
    max_gross_exposure_pct=80,
    max_positions=5,
).run(strategies_by_symbol, bars_by_symbol, stop_percent=4.0)
```

Limites: custo/slippage e uniforme entre ativos; nao ha borrow/funding,
liquidacao, profundidade, impacto, FX de conversao ou calendario de bolsa.
Como a curva usa a uniao dos timestamps, metricas anualizadas podem ser
enviesadas quando os mercados tem sessoes/feriados diferentes. Use o resultado
como ferramenta de pesquisa, nao como prova de rentabilidade ou autorizacao.

## Strategy Lab

`StrategyLab` registra candidatos apenas de familias internas allowlisted (`ma_cross`, `rsi_reversion`, `vol_breakout`), valida seus parametros por construtores, gera grades cartesianas limitadas e persiste experimentos em SQLite. Cada experimento inclui SHA-256 do dataset e da configuracao, janelas walk-forward, retornos OOS, proporcao de janelas positivas e alertas heurísticos.

```python
from investai_core import Database
from investai_quant import StrategyLab, WFConfig

lab = StrategyLab(Database("memory/strategy_lab.db"))
candidate = lab.register_candidate("MA 5/20", "ma_cross", {"fast": 5, "slow": 20})
experiment = lab.evaluate(candidate.id, bars, WFConfig(train_bars=500, test_bars=100))
print(experiment.to_dict())
```

`WFConfig` aceita `purge_bars` e `embargo_bars`; ambos entram no hash do protocolo e no relatorio de cada janela. Purge remove barras do fim do treino; embargo cria intervalo entre o fim nominal do treino e o inicio do teste. Os valores padrao sao zero para compatibilidade retroativa.

`StrategyLab.evaluate_nested(candidate_ids, bars, outer_config, inner_config)` escolhe candidatos apenas por walk-forward interno aplicado ao segmento de treino externo e mede o selecionado no teste externo intocado. A lista de candidatos precisa ser pre-registrada; nenhum status e promovido automaticamente.

`StrategyLab.compare_experiments(...)` compara experimentos somente quando dataset, protocolo, simbolo, timeframe e numero de janelas OOS coincidem. Usa circular block bootstrap e ajuste step-down de Holm; exige por padrao oito janelas para classificar evidencia como `EXPLORATORY_REVIEW`. Amostras menores recebem `INSUFFICIENT_EVIDENCE`.

Limites: a inferencia e exploratoria e sensivel a tamanho da amostra, block_size e dependencia temporal. Nao substitui White SPA/Reality Check, Probability of Backtest Overfitting, validação cross-market/regime ou revisao independente. `REVIEW_REQUIRED` e `EXPLORATORY_REVIEW` nao significam edge provado; candidatos continuam `RESEARCH_ONLY`. Nao ha otimizacao irrestrita, paper trading ou execucao.
