# INVEST AI DATA — camada de dados de mercado

Camada de ingestão multi-mercado, normalização, validação, cache e proveniência.

## Componentes

- `provider.py`: contrato `MarketDataProvider`, registro de provedores e pipeline.
- `normalize.py` / `validators.py`: timestamps, OHLCV, finitude, integridade e qualidade dos candles.
- `candles.py`: cache SQLite, migração de bancos antigos e persistência de `asset_class`/`adjusted`.
- `sources/kucoin.py` e `sources/binance.py`: adaptadores REST públicos; dependem de rede e contrato externo.
- `sources/synthetic.py`: fonte sintética explicitamente marcada como simulada.
- `sources/csv_history.py`: importador CSV local estrito, sem rede.

## CSV local

Cabeçalho requer `open,high,low,close,volume` e um campo temporal `open_time_ms` (epoch ms) ou `timestamp`, `datetime` ou `date` ISO-8601 com fuso. `symbol`, `timeframe` e `adjusted` são opcionais. Se `symbol`/`timeframe` estiverem ausentes, o arquivo é interpretado como o ativo/timeframe solicitados. `adjusted`, quando presente, deve ser `true` ou `false`.

```python
from investai_core import AssetClass, Database
from investai_data import CandleStore, CsvHistorySource, DataService, ProviderRegistry

registry = ProviderRegistry()
registry.register(CsvHistorySource("dados/ativo.csv", asset_class=AssetClass.EQUITY))
service = DataService(registry, CandleStore(Database("memory/market.db")))
result = service.fetch("csv_history", "PETR4", "1d", limit=500)
```

Linhas/cabeçalhos malformados são rejeitados ou contabilizados pelo pipeline; o importador não inventa nem corrige candles.

## Limites

Provedores REST dependem de disponibilidade/alterações externas. Ainda faltam streaming, checkpoint incremental completo, calendário de mercado, corporate actions e reconciliação independente de múltiplas fontes.

## Testes

```bash
python -m pytest investai_data/tests -q
```
