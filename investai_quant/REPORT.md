> **RELATÓRIO DA IMPLEMENTAÇÃO INICIAL:** conteúdo histórico. Para o estado consolidado, interfaces e limitações atuais, consulte o `README.md` deste pacote, o `CHANGELOG.md` e `docs/ARCHITECTURE_STATUS.md`.

# RELATÓRIO TÉCNICO — INVEST AI QUANT

Data: 2026-12-22 · Pacote 3/5 · Versão 0.1.0

## 1. Evidência de testes (executados)

```
$ python -m pytest investai_quant/tests -q
89 passed in 0.09s
```

| Arquivo de teste | Testes |
|---|---|
| test_metrics_costs.py | 25 |
| test_backtest.py | 12 |
| test_indicators.py | 15 |
| test_strategies.py | 14 |
| test_walkforward.py | 14 |
| (somatório com subcasos) | **89** |

Cobertura (suíte completa): `backtest.py` **100%**, `costs.py` 100%,
`walkforward.py` 99%, `metrics.py` 98%, `strategies.py` 98%,
`indicators.py` 97%.

## 2. Features implementadas (status)

| Feature | Status | Evidência |
|---|---|---|
| SMA/EMA/RSI(Wilder)/ATR(Wilder)/Bollinger | **FUNCIONAL** | valores conferidos à mão (ex.: ATR semente `(1+2.5+1.5)/3`); RSI 100/0 em séries monotônicas |
| 3 estratégias → `Signal` | **FUNCIONAL** | tendências fabricadas → LONG/FLAT; warmup `WARMUP` |
| Backtester com taxas+slippage | **FUNCIONAL** | round-trip exato 1000→1200 sem custo; com custo < sem custo |
| Stop intrabar conservador (gap = abertura) | **FUNCIONAL** | 2 testes: fill no stop 95.0; gap abre em 90 → fill 90 |
| Mark-to-market por barra | **FUNCIONAL** | equity barra = qty×close |
| Força de encerramento (`END`) | **FUNCIONAL** | trade final sempre registrado |
| Métricas (Sharpe/Sortino/DD/CAGR/PF/…) | **FUNCIONAL** | DD conhecido `[100,120,60,90]` = 50%; `None` quando não calculável (nunca inventa) |
| Walk-forward anti-leakage | **FUNCIONAL** | contiguidade, sem sobreposição treino×teste, `step>test` rejeitado |
| `detect_overfitting` W1/W2/W3 | **FUNCIONAL** | 4 cenários (saudável + cada warning) |
| `CostModel` validado (<10%) | **FUNCIONAL** | imutável; defaults iguais ao legado |
| `config_hash` por relatório | **FUNCIONAL** | reproduzível; muda com parâmetros |
| Vendas a descoberto no backtest | **PENDENTE** | ver §5 |
| Otimização de hiperparâmetros | **PENDENTE** | ver §5 |

## 3. Limitações conhecidas

1. Backtest cobre apenas `LONG` (entrada/saída); sem short, sem alavancagem.
2. Só uma posição por vez, tudo-em-nada fração 100% do caixa.
3. Custos do `CostModel` são **do backtest**; o `SimulationEngine`
   legado mantém os próprios (0.001/0.0005) — valores alinhados por
   convenção, sem compartilhamento de código (evita acoplamento).
4. CAGR em períodos < 1 ano pode retornar `None` (overflow tratado —
   métrica não aplicável, não inventada).
5. Sem custos de funding/rollover/taxas de swap.

## 4. Compatibilidade

- Só importa `investai_core` (matriz auditada ok).
- **QUANT→DATA**: `test_data_quant_risk.py` consome `Bar` do DATA
  (120 barras) e roda backtest real — **executado, ok**.
- **QUANT→RISK**: `atr_position_size` alimenta
  `RiskAuthorizationService.authorize_and_open` — **executado, ok**
  (abertura simulada aprovada pelo gate legado).
- **QUANT→BRAIN**: indicadores (`ema`/`rsi`) alimentam o
  `MarketAdvisor` — **executado em `test_full_chain.py`, ok**.

## 5. Features não implementadas

- Backtest com `SHORT`, sizing fração, múltiplas posições simultâneas.
- Otimização/walk-forward com escolha automática de parâmetros
  (hoje o walk-forward apenas **reporta** — por design anti-leakage).
- Custos de funding, taxas de troca, impacto de mercado por volume.
- Paralelização de janelas walk-forward.

## 6. Instalação Termux (validação)

```bash
pkg install python
cd ~/invest-ai
python -m pytest investai_quant/tests -v      # esperado: 89 passed
```
