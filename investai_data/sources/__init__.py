"""Adaptadores de fontes de dados do INVEST AI DATA.

Todos usam SOMENTE a biblioteca padrao (urllib/json). Nenhuma chave de
API e aceita ou embutida. Cada adaptador converte payload nativo para o
formato canonico do pipeline.
"""

from investai_data.sources.binance import BinanceRestSource
from investai_data.sources.csv_history import CsvHistorySource
from investai_data.sources.kucoin import KuCoinRestSource
from investai_data.sources.synthetic import SyntheticSource

__all__ = [
    "BinanceRestSource",
    "CsvHistorySource",
    "KuCoinRestSource",
    "SyntheticSource",
]
