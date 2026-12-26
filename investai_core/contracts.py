"""Contratos de dominio compartilhados entre CORE, DATA, QUANT, RISK e BRAIN.

Estes tipos sao a lingua comum dos modulos. E proibido duplicar esses
tipos em outros pacotes; importe de investai_core.contracts.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from math import isfinite

from investai_core.errors import ContractError

_TIMEFRAME_MS = {
    "1m": 60_000,
    "5m": 300_000,
    "15m": 900_000,
    "1h": 3_600_000,
    "4h": 14_400_000,
    "1d": 86_400_000,
    "1w": 604_800_000,
}


class AssetClass(str, Enum):
    CRYPTO = "CRYPTO"
    EQUITY = "EQUITY"
    ETF = "ETF"
    FX = "FX"
    FUTURE = "FUTURE"
    BOND = "BOND"
    COMMODITY = "COMMODITY"


class Timeframe(str, Enum):
    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"
    W1 = "1w"


def timeframe_ms(timeframe: str) -> int:
    """Retorna a duracao em milissegundos de um timeframe valido."""
    try:
        return _TIMEFRAME_MS[str(timeframe)]
    except KeyError:
        raise ContractError(
            f"Timeframe invalido: {timeframe!r}. "
            f"Validos: {sorted(_TIMEFRAME_MS)}"
        ) from None


def is_valid_timeframe(timeframe: str) -> bool:
    return str(timeframe) in _TIMEFRAME_MS


@dataclass(frozen=True)
class Bar:
    """Barra OHLCV normalizada — contrato unico entre modulos.

    Regras (validadas na construcao, violacoes geram ContractError):
    - open_time obrigatoriamente com fuso horario (UTC recomendado);
    - precos finitos e positivos; high >= low; low <= close <= high;
    - volume finito e nao negativo;
    - timeframe deve ser um dos suportados.
    """

    symbol: str
    timeframe: str
    open_time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    asset_class: str = AssetClass.CRYPTO.value
    adjusted: bool = False

    def __post_init__(self):
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ContractError("Bar.symbol deve ser nao-vazio.")
        if not is_valid_timeframe(self.timeframe):
            raise ContractError(f"Bar.timeframe invalido: {self.timeframe!r}")
        if not isinstance(self.open_time, datetime):
            raise ContractError("Bar.open_time deve ser datetime.")
        if (self.open_time.tzinfo is None
                or self.open_time.utcoffset() is None):
            raise ContractError("Bar.open_time deve possuir fuso horario valido.")

        for name in ("open", "high", "low", "close", "volume"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ContractError(f"Bar.{name} deve ser numerico.")
            try:
                finite = isfinite(float(value))
            except (OverflowError, TypeError, ValueError):
                finite = False
            if not finite:
                raise ContractError(f"Bar.{name} deve ser finito.")

        if self.open <= 0 or self.high <= 0 or self.low <= 0 or self.close <= 0:
            raise ContractError("Precos de Bar devem ser positivos.")
        if self.high < self.low:
            raise ContractError("Bar.high nao pode ser menor que Bar.low.")
        if not self.low <= self.open <= self.high:
            raise ContractError("Bar.open deve estar entre low e high.")
        if not self.low <= self.close <= self.high:
            raise ContractError("Bar.close deve estar entre low e high.")
        if self.volume < 0:
            raise ContractError("Bar.volume nao pode ser negativo.")
        if (not isinstance(self.asset_class, str)
                or self.asset_class not in {member.value for member in AssetClass}):
            raise ContractError(f"AssetClass invalido: {self.asset_class!r}")
        if not isinstance(self.adjusted, bool):
            raise ContractError("Bar.adjusted deve ser bool.")
