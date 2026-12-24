"""Cache de candles em SQLite (por simbolo/timeframe) com UPSERT.

- Tabela primaria composta: (symbol, timeframe, open_time) — impossibilita
  duplicatas no armazenamento.
- UPSERT atualiza candles em formacao sem perder historico.
- Nome de tabela validado contra injecao de SQL (so [A-Za-z0-9_]).
- Nao toca em nenhum banco legado: use um arquivo proprio sob
  INVEST_AI_HOME (ex.: <home>/candles.db).
"""

from datetime import datetime, timezone

from investai_core.contracts import Bar
from investai_core.errors import ContractError, StorageError
from investai_core.storage import Database

def _table_safe(name: str) -> bool:
    """So letras, digitos e underscore (bloqueia injecao de SQL)."""
    return bool(name) and all(c.isalnum() or c == "_" for c in name)


class CandleStore:
    """Persistencia de barras OHLCV normalizadas."""

    def __init__(self, database: Database, table: str = "candles"):
        if not _table_safe(table):
            raise ContractError(
                f"Nome de tabela invalido: {table!r} "
                "(apenas letras e digitos)"
            )
        self.db = database
        self.table = table
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.connect() as con:
            con.execute(
                f"CREATE TABLE IF NOT EXISTS {self.table} ("
                "symbol TEXT NOT NULL,"
                "timeframe TEXT NOT NULL,"
                "open_time INTEGER NOT NULL,"
                "open REAL NOT NULL,"
                "high REAL NOT NULL,"
                "low REAL NOT NULL,"
                "close REAL NOT NULL,"
                "volume REAL NOT NULL,"
                "source TEXT,"
                "fetched_at TEXT NOT NULL,"
                "PRIMARY KEY (symbol, timeframe, open_time))"
            )

    @staticmethod
    def _to_row(bar: Bar, source: str) -> tuple:
        return (
            bar.symbol,
            bar.timeframe,
            int(bar.open_time.timestamp() * 1000),
            bar.open,
            bar.high,
            bar.low,
            bar.close,
            bar.volume,
            source,
            datetime.now(timezone.utc).isoformat(),
        )

    @staticmethod
    def _to_bar(row) -> Bar:
        from investai_data.normalize import epoch_ms_to_datetime

        return Bar(
            symbol=row["symbol"],
            timeframe=row["timeframe"],
            open_time=epoch_ms_to_datetime(row["open_time"]),
            open=row["open"],
            high=row["high"],
            low=row["low"],
            close=row["close"],
            volume=row["volume"],
            asset_class="CRYPTO",
        )

    def save(self, bars: list, source: str = "") -> int:
        """Upsert das barras; retorna a quantidade gravada."""
        if not bars:
            return 0
        sql = (
            f"INSERT INTO {self.table} "
            "(symbol, timeframe, open_time, open, high, low, close, "
            " volume, source, fetched_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(symbol, timeframe, open_time) DO UPDATE SET "
            "open=excluded.open, high=excluded.high, low=excluded.low, "
            "close=excluded.close, volume=excluded.volume, "
            "source=excluded.source, fetched_at=excluded.fetched_at"
        )
        rows = [self._to_row(bar, source) for bar in bars]
        try:
            with self.db.connect() as con:
                con.executemany(sql, rows)
        except StorageError:
            raise
        except Exception as exc:  # pragma: no cover - defesa
            raise StorageError(f"Falha ao gravar candles: {exc}") from exc
        return len(rows)

    def load(
        self,
        symbol: str,
        timeframe: str,
        start_ms: int | None = None,
        end_ms: int | None = None,
        limit: int | None = None,
    ) -> list:
        """Carrega barras em ordem cronologica (ascendente)."""
        clauses = ["symbol = ?", "timeframe = ?"]
        params: list = [symbol, timeframe]
        if start_ms is not None:
            clauses.append("open_time >= ?")
            params.append(int(start_ms))
        if end_ms is not None:
            clauses.append("open_time <= ?")
            params.append(int(end_ms))
        sql = (
            f"SELECT * FROM {self.table} WHERE {' AND '.join(clauses)} "
            "ORDER BY open_time ASC"
        )
        if limit is not None:
            sql += " LIMIT ?"
            params.append(int(limit))
        with self.db.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._to_bar(row) for row in rows]

    def latest(self, symbol: str, timeframe: str) -> Bar | None:
        """Retorna a barra mais RECENTe (ou None)."""
        with self.db.connect() as con:
            row = con.execute(
                f"SELECT * FROM {self.table} WHERE symbol = ? "
                "AND timeframe = ? ORDER BY open_time DESC LIMIT 1",
                (symbol, timeframe),
            ).fetchone()
        return self._to_bar(row) if row else None

    def count(self, symbol: str | None = None) -> int:
        if symbol is None:
            sql = f"SELECT COUNT(*) FROM {self.table}"
            params: tuple = ()
        else:
            sql = f"SELECT COUNT(*) FROM {self.table} WHERE symbol = ?"
            params = (symbol,)
        with self.db.connect() as con:
            return int(con.execute(sql, params).fetchone()[0])

    def last_time_ms(self, symbol: str, timeframe: str) -> int | None:
        with self.db.connect() as con:
            row = con.execute(
                f"SELECT MAX(open_time) FROM {self.table} "
                "WHERE symbol = ? AND timeframe = ?",
                (symbol, timeframe),
            ).fetchone()
        return int(row[0]) if row and row[0] is not None else None
