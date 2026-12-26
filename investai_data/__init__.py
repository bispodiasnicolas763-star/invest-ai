"""INVEST AI DATA — camada de dados de mercado.

Pacote 2 de 5 da arquitetura modular do INVEST AI.

Responsabilidades:
- Providers de dados (interfaces + registry)
- Adaptadores multi-market (KuCoin, Binance HTTP, sintetico)
- Normalizacao OHLCV -> investai_core.contracts.Bar
- Validacao de qualidade (OHLCV invalido, incompleto, duplicado, desatualizado)
- Cache de candles em SQLite (CandleStore) com UPSERT

Rede: apenas HTTP via biblioteca padrao (urllib). Nenhuma credencial e
suportada — fontes publicas sem chave. Se a rede estiver indisponivel o
provider levanta ProviderError (nunca inventa dados).

Marcacao de recursos:
- KuCoin / Binance HTTP: FUNCIONAIS (dependem de rede externa)
- Sintetico: SIMULADO (deterministico, para testes)
"""

from investai_data.candles import CandleStore
from investai_data.normalize import canonical_to_bar, epoch_ms_to_datetime
from investai_data.provider import (
    MarketDataProvider,
    ProviderRegistry,
    ProviderResult,
)
from investai_data.sources.csv_history import CsvHistorySource
from investai_data.service import DataService, default_registry
from investai_data.validators import (
    check_canonical,
    detect_gaps,
    sort_and_dedupe,
    summarize,
)

__all__ = [
    "CandleStore",
    "CsvHistorySource",
    "DataService",
    "MarketDataProvider",
    "ProviderRegistry",
    "ProviderResult",
    "canonical_to_bar",
    "check_canonical",
    "default_registry",
    "detect_gaps",
    "epoch_ms_to_datetime",
    "sort_and_dedupe",
    "summarize",
]
from investai_data.ingest import IncrementalIngestor, IngestionReport, RetryPolicy

__all__ += ["IncrementalIngestor", "IngestionReport", "RetryPolicy"]
