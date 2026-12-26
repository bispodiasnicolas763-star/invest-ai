"""DataService — pipeline unico: fonte -> validacao -> Bar -> cache.

Camada de alto nivel usada pelo restante do sistema. Nao faz chamadas de
risco nem decisoes: apenas entrega barras validadas e estatisticas.
"""

from datetime import datetime

from investai_data.candles import CandleStore
from investai_data.provider import (
    MarketDataProvider,
    ProviderRegistry,
    ProviderResult,
    build_result,
)
from investai_data.validators import summarize


def default_registry() -> ProviderRegistry:
    """Registry com os providers oficiais do pacote."""
    from investai_data.sources import (
        BinanceRestSource,
        KuCoinRestSource,
        SyntheticSource,
    )

    registry = ProviderRegistry()
    registry.register(KuCoinRestSource())
    registry.register(BinanceRestSource())
    registry.register(SyntheticSource())
    return registry


class DataService:
    """Fachada de coleta com validacao e cache opcional."""

    def __init__(
        self,
        registry: ProviderRegistry | None = None,
        store: CandleStore | None = None,
    ):
        self.registry = registry or default_registry()
        self.store = store

    def fetch(
        self,
        source: str,
        symbol: str,
        timeframe: str,
        *,
        limit: int = 100,
        end_time: datetime | None = None,
        persist: bool = True,
    ) -> ProviderResult:
        """Coleta, valida, ordena e (opcionalmente) persiste barras.

        - Linhas invalidas sao rejeitadas com motivo (stats['reasons']).
        - Duplicatas exatas sao removidas (mantida a ultima versao).
        - `persist=True` grava no CandleStore (se houver) via UPSERT.
        """
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("symbol deve ser texto nao-vazio")
        if not isinstance(timeframe, str) or not timeframe.strip():
            raise ValueError("timeframe deve ser texto nao-vazio")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit deve ser inteiro >= 1")
        if end_time is not None and (
            not isinstance(end_time, datetime)
            or end_time.tzinfo is None
            or end_time.utcoffset() is None
        ):
            raise ValueError("end_time deve possuir fuso horario")

        provider: MarketDataProvider = self.registry.get(source)
        rows = provider.fetch_rows(
            symbol, timeframe, limit=limit, end_time=end_time
        )
        result = build_result(
            source=provider.name,
            rows=rows,
            symbol=symbol,
            timeframe=timeframe,
            asset_class=provider.asset_class,
        )
        stats = dict(result.stats)
        stats["simulated"] = provider.simulated
        stats["asset_class"] = provider.asset_class
        stats["quality"] = summarize(list(result.bars), timeframe)

        if persist and self.store is not None and result.bars:
            saved = self.store.save(list(result.bars), source=provider.name)
            stats["persisted"] = saved

        return ProviderResult(
            bars=result.bars, source=result.source, stats=stats
        )

    def cached(
        self, symbol: str, timeframe: str, **kwargs
    ) -> list:
        """Le barras do cache (sem rede). Exige store configurado."""
        if self.store is None:
            raise RuntimeError("DataService sem CandleStore configurado.")
        return self.store.load(symbol, timeframe, **kwargs)
