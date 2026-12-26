"""Importador local de historico OHLCV para qualquer classe de ativo.

Formato aceito: CSV UTF-8 com colunas Open, High, Low, Close, Volume e
um campo temporal `open_time_ms` (epoch em milissegundos) ou timestamp
ISO-8601 com fuso (`timestamp`, `datetime` ou `date`). Colunas `symbol`
e `timeframe` sao opcionais; quando ausentes, o arquivo representa o
ativo/timeframe solicitados. Nao faz resampling nem inventa candles.
"""

import csv
from datetime import datetime, timezone
from pathlib import Path

from investai_core.contracts import AssetClass
from investai_core.errors import ProviderError
from investai_data.provider import MarketDataProvider


class CsvHistorySource(MarketDataProvider):
    """Fonte historica local, configuravel para qualquer AssetClass."""

    name = "csv_history"
    simulated = False

    def __init__(self, path, *, asset_class: str = AssetClass.EQUITY.value):
        self.path = Path(path)
        if isinstance(asset_class, AssetClass):
            asset_class = asset_class.value
        if not isinstance(asset_class, str) or asset_class not in {
            item.value for item in AssetClass
        }:
            raise ValueError("asset_class invalida")
        self.asset_class = asset_class

    @staticmethod
    def _timestamp_ms(row: dict, fields: set[str]) -> int:
        if "open_time_ms" in fields:
            raw = (row.get("open_time_ms") or "").strip()
            try:
                value = int(raw)
            except (TypeError, ValueError):
                raise ProviderError("open_time_ms deve ser epoch ms inteiro") from None
            if value <= 0:
                raise ProviderError("open_time_ms deve ser positivo")
            return value

        column = next(
            (name for name in ("timestamp", "datetime", "date")
             if name in fields),
            None,
        )
        if column is None:
            raise ProviderError(
                "CSV precisa de open_time_ms, timestamp, datetime ou date"
            )
        raw = (row.get(column) or "").strip()
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            raise ProviderError(
                f"timestamp ISO-8601 invalido: {raw!r}"
            ) from None
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ProviderError(
                "timestamp ISO-8601 precisa incluir fuso horario"
            )
        return int(parsed.astimezone(timezone.utc).timestamp() * 1000)

    def fetch_rows(
        self,
        symbol: str,
        timeframe: str,
        *,
        limit: int = 100,
        end_time: datetime | None = None,
    ) -> list:
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("symbol deve ser texto nao-vazio")
        if not isinstance(timeframe, str) or not timeframe.strip():
            raise ValueError("timeframe deve ser texto nao-vazio")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit deve ser inteiro >= 1")
        end_ms = None
        if end_time is not None:
            if (not isinstance(end_time, datetime)
                    or end_time.tzinfo is None
                    or end_time.utcoffset() is None):
                raise ValueError("end_time deve possuir fuso horario")
            end_ms = int(end_time.timestamp() * 1000)
        if not self.path.is_file():
            raise ProviderError(f"Arquivo CSV inexistente: {self.path}")

        rows = []
        try:
            with self.path.open("r", encoding="utf-8-sig", newline="") as file:
                reader = csv.DictReader(file)
                if not reader.fieldnames:
                    raise ProviderError("CSV sem cabecalho")
                normalized = {
                    original: original.strip().lower()
                    for original in reader.fieldnames
                }
                normalized_names = list(normalized.values())
                if (any(not name for name in normalized_names)
                        or len(set(normalized_names)) != len(normalized_names)):
                    raise ProviderError(
                        "CSV possui cabecalho vazio ou coluna duplicada"
                    )
                fields = set(normalized_names)
                required = {"open", "high", "low", "close", "volume"}
                missing = required - fields
                if missing:
                    raise ProviderError(
                        "CSV sem colunas obrigatorias: "
                        + ", ".join(sorted(missing))
                    )
                for raw in reader:
                    if not raw or not any(
                        value is not None and str(value).strip()
                        for value in raw.values()
                    ):
                        continue
                    if None in raw and raw[None]:
                        raise ProviderError(
                            "CSV possui mais valores do que colunas no cabecalho"
                        )
                    row = {
                        normalized[key]: (value or "").strip()
                        for key, value in raw.items()
                        if key in normalized
                    }
                    if "symbol" in fields and row.get("symbol", "").upper() != symbol.upper():
                        continue
                    if "timeframe" in fields and row.get("timeframe", "") != timeframe:
                        continue
                    timestamp = self._timestamp_ms(row, fields)
                    if end_ms is not None and timestamp > end_ms:
                        continue
                    adjusted = False
                    if "adjusted" in fields:
                        adjusted_raw = row.get("adjusted", "").lower()
                        if adjusted_raw not in {"true", "false"}:
                            adjusted = adjusted_raw
                        else:
                            adjusted = adjusted_raw == "true"
                    try:
                        canonical = {
                            "open_time_ms": timestamp,
                            "open": float(row["open"]),
                            "high": float(row["high"]),
                            "low": float(row["low"]),
                            "close": float(row["close"]),
                            "volume": float(row["volume"]),
                            "adjusted": adjusted,
                        }
                    except (TypeError, ValueError, OverflowError):
                        # Mantem linha invalida para que pipeline canonico
                        # contabilize o motivo; nenhum valor e corrigido.
                        canonical = {
                            "open_time_ms": timestamp,
                            "open": row.get("open"),
                            "high": row.get("high"),
                            "low": row.get("low"),
                            "close": row.get("close"),
                            "volume": row.get("volume"),
                            "adjusted": adjusted,
                        }
                    rows.append(canonical)
        except ProviderError:
            raise
        except (OSError, UnicodeError, csv.Error) as exc:
            raise ProviderError(f"Falha ao ler CSV {self.path}: {exc}") from exc

        rows.sort(key=lambda item: item["open_time_ms"])
        return rows[-limit:]
