# INVEST AI DATA — camada de dados de mercado

Pacote 2 de 5 da arquitetura modular do INVEST AI.

## O que é

| Módulo | Responsabilidade |
|---|---|
| `provider.py` | `MarketDataProvider` (contrato), `ProviderRegistry`, pipeline de validação |
| `normalize.py` | Canônico → `Bar` (epoch ms → UTC, defesa em profundidade) |
| `validators.py` | Rejeição com motivo: `MISSING_FIELD`, `NON_FINITE`, `HIGH_LT_LOW`, `CLOSE_OUT_OF_RANGE`… + `detect_gaps`, `summarize` |
| `candles.py` | `CandleStore` — cache SQLite com UPSERT e PK composta |
| `sources/kucoin.py` | Adaptador REST KuCoin (**FUNCIONAL**, sem chave) |
| `sources/binance.py` | Adaptador REST Binance (**FUNCIONAL**, mesmo endpoint público do legado) |
| `sources/synthetic.py` | Gerador determinístico (**SIMULADO**, `simulated=True`) |
| `service.py` | `DataService` — fonte → validação → Bar → cache |

Regra de ouro: **dado inválido é rejeitado com motivo, nunca inventado.**

## Instalação

**Dependências: NENHUMA externa** (HTTP via `urllib`, cache via `sqlite3`).

```bash
# Termux (Android)
pkg install python
cd ~/invest-ai
python -m pytest investai_data/tests -v
```

> Os adaptadores KuCoin/Binance são funcionais mas dependem de rede
> externa; em sandbox offline os testes exercitam o caminho de falha
> (`ProviderError`) por injeção — nenhum teste usa rede.

## Interfaces de integração

```python
from investai_data import DataService, CandleStore, default_registry
from investai_core import Database, Bar

store = CandleStore(Database("memory/candles.db"))
svc = DataService(default_registry(), store)

result = svc.fetch("kucoin", "BTCUSDT", "1h", limit=100)
# result.bars: tuple[Bar]  |  result.stats: recebidos/rejeitados/motivos
# result.stats["simulated"] = False  (True só p/ sintético)

cached = svc.cached("BTCUSDT", "1h", limit=50)   # sem rede
```

## Segurança

- Sem chaves/credenciais; fontes públicas apenas.
- Sem injeção de SQL: nomes de tabela validados (`[A-Za-z0-9_]`).
- Falha de rede → `ProviderError` (nunca dados fabricados).

## Testes

```bash
python -m pytest investai_data/tests -v    # 65 testes
```
