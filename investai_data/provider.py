"""Interfaces de providers de dados e registry de fontes."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import ClassVar

from investai_data.validators import check_canonical, sort_and_dedupe


@dataclass(frozen=True)
class ProviderResult:
    """Resultado de uma coleta: barras aceitas + estatisticas."""

    bars: tuple
    source: str
    stats: dict = field(default_factory=dict)

    @property
    def accepted(self) -> int:
        return len(self.bars)

    @property
    def rejected(self) -> int:
        return int(self.stats.get("rejected", 0))


class MarketDataProvider(ABC):
    """Contrato de um provider de mercado.

    O provider expoe APENAS `fetch_rows` (linhas canonicas). Cada
    adaptador e responsavel por:
    - converter o payload nativo para o formato canonico
      {"open_time_ms", "open", "high", "low", "close", "volume"};
    - ordenar do mais antigo para o mais recente;
    - declarar `name`, `asset_class` e `simulated` (True somente para
      fontes sinteticas/simuladas).

    O provider NUNCA valida os valores (etapa do pipeline) e NUNCA
    preenche dados faltantes com valores inventados.
    """

    name: ClassVar[str]
    asset_class: ClassVar[str] = "CRYPTO"
    simulated: ClassVar[bool] = False

    @abstractmethod
    def fetch_rows(
        self,
        symbol: str,
        timeframe: str,
        *,
        limit: int = 100,
        end_time: datetime | None = None,
    ) -> list:
        """Retorna linhas canonicas ascendentes (mais antiga primeiro)."""


class ProviderRegistry:
    """Registro de providers por nome (evita imports ad-hoc espalhados)."""

    def __init__(self):
        self._sources: dict = {}

    def register(self, provider: MarketDataProvider) -> None:
        if not isinstance(provider, MarketDataProvider):
            raise TypeError("Provider deve derivar de MarketDataProvider.")
        name = getattr(provider, "name", "")
        if not name or not isinstance(name, str):
            raise ValueError("Provider sem nome valido.")
        if name in self._sources:
            raise ValueError(f"Provider duplicado: {name}")
        self._sources[name] = provider

    def get(self, name: str) -> MarketDataProvider:
        try:
            return self._sources[name]
        except KeyError:
            raise KeyError(
                f"Provider desconhecido: {name!r}. "
                f"Disponiveis: {sorted(self._sources)}"
            ) from None

    def names(self) -> list:
        return sorted(self._sources)


def build_result(
    source: str,
    rows: list,
    symbol: str,
    timeframe: str,
    asset_class: str,
) -> ProviderResult:
    """Pipeline canonico: valida -> Bar -> ordena/deduplica -> stats.

    Linhas invalidas sao REJEITADAS com motivo (nunca corrigidas).
    """
    from investai_data.normalize import canonical_to_bar

    accepted = []
    reasons: dict = {}
    for row in rows:
        reason = check_canonical(row)
        if reason is None:
            try:
                bar = canonical_to_bar(
                    row, symbol, timeframe, asset_class=asset_class
                )
            except Exception:
                reason = "CONTRACT_ERROR"
        if reason is not None:
            reasons[reason] = reasons.get(reason, 0) + 1
            continue
        accepted.append(bar)

    bars = sort_and_dedupe(accepted)
    stats = {
        "received": len(rows),
        "accepted": len(bars),
        "rejected": len(rows) - len(bars),
        "duplicate_dropped": len(accepted) - len(bars),
        "reasons": dict(sorted(reasons.items())),
    }
    return ProviderResult(
        bars=tuple(bars), source=source, stats=stats
    )
