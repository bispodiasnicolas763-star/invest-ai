> **RELATÓRIO DA IMPLEMENTAÇÃO INICIAL:** conteúdo histórico. Para o estado consolidado, interfaces e limitações atuais, consulte o `README.md` deste pacote, o `CHANGELOG.md` e `docs/ARCHITECTURE_STATUS.md`.

# RELATÓRIO TÉCNICO — INVEST AI DATA

Data: 2026-12-22 · Pacote 2/5 · Versão 0.1.0

## 1. Evidência de testes (executados)

```
$ python -m pytest investai_data/tests -q
65 passed in 0.20s
```

| Arquivo de teste | Testes |
|---|---|
| test_validators.py | 19 |
| test_sources.py | 16 |
| test_providers.py | 14 |
| test_candles.py | 11 |
| test_normalize.py | 5 |

Cobertura (suíte completa com `--cov`): `validators.py` 99%,
`candles.py` 94%, `service.py` 100%, `synthetic.py` 95%,
`binance.py` 88%, `kucoin.py` 78% (linhas de rede não exercitáveis
offline — ver §3), `_http.py` 65% (caminhos de erro testados por
injeção; sucesso real exige rede).

## 2. Features implementadas (status)

| Feature | Status | Evidência |
|---|---|---|
| Contrato `MarketDataProvider` + registry | **FUNCIONAL** | 5 testes (duplicado/desconhecido/tipo) |
| Pipeline validação→Bar→dedupe→stats | **FUNCIONAL** | test_providers: motivos `MISSING_FIELD`/`NON_FINITE`/`NOT_A_DICT`, duplicatas |
| Rejeição com motivo (nunca inventa) | **FUNCIONAL** | test_validators: 12 códigos de motivo |
| Deteção de buracos/stale (`detect_gaps`, `summarize`) | **FUNCIONAL** | séries fabricadas com gap de 1 candle |
| `CandleStore` UPSERT + range + limit | **FUNCIONAL** | roundtrip, update, ordenação |
| Guarda de nome de tabela (SQLi) | **FUNCIONAL** | `candles; DROP…` → `ContractError` |
| Adaptador KuCoin | **FUNCIONAL** (rede externa) | mapeamento posicional testado com payload real de forma; falha de rede → `ProviderError` |
| Adaptador Binance | **FUNCIONAL** (rede externa) | idem (mesmo endpoint do legado) |
| Fonte sintética determinística | **SIMULADO** (`simulated=True`) | mesmo seed = mesma série; grade alinhada; 0 rejeições em 50 barras |
| Cache offline (`svc.cached`) | **FUNCIONAL** | test_full_chain lê 120 barras do cache |

## 3. Limitações conhecidas

1. **Rede não exercitável no sandbox** (host `data-api.binance.vision`
   bloqueado): adaptadores REAIS não foram validados contra a API viva
   nesta sessão; o contrato de payload está fixado em testes com
   exemplos documentais e o caminho de falha está coberto. **Validação
   Termux com rede é obrigatória antes do uso real** (§6).
2. KuCoin converte apenas pares quote USDT/USDC/USD (resto →
   `ValidationError` — sem adivinhar formatos).
3. Sem websockets/streaming; apenas REST GET paginado por `limit`.
4. Ajuste de dividendos/splits (`adjusted`) não é aplicado — flag
   existe no `Bar` mas nenhum provider a seta hoje.

## 4. Compatibilidade

- Só importa `investai_core` (matriz auditada, `tests_integration` ok).
- Barras produzidas são `Bar` do CORE → consumidas por QUANT
  (backtest) e pelos testes de integração `DATA→QUANT→RISK`
  (**2 testes end-to-end executados com 100–120 barras reais do
  gerador**).

## 5. Features não implementadas

- Streaming (websocket) KuCoin/Binance.
- Providers de ações/FX/futuros (somente `CRYPTO` declarado).
- Persistência automática de metadados de coleta ( freshness por
  símbolo).
- Retry/backoff automático em falhas transientes.

## 6. Instalação Termux (validação)

```bash
pkg install python
cd ~/invest-ai
python -m pytest investai_data/tests -v        # esperado: 65 passed
# com rede (validacao opcional obrigatoria antes de uso real):
python -c "
from investai_data import DataService
r = DataService().fetch('kucoin','BTCUSDT','1h',limit=5)
print(r.accepted, r.stats['reasons'])
"                                              # deve imprimir 5 {}
```
