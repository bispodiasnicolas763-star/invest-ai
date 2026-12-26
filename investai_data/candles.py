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
    """Identificador ASCII restrito (bloqueia injecao e caracteres exoticos)."""
    return (
        isinstance(name, str) and bool(name)
        and all(c.isascii() and (c.isalnum() or c == "_") for c in name)
    )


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
                "asset_class TEXT NOT NULL DEFAULT 'CRYPTO',"
                "adjusted INTEGER NOT NULL DEFAULT 0,"
                "PRIMARY KEY (symbol, timeframe, open_time))"
            )
            # Upgrade tables created by v0.1.0 without changing existing rows.
            columns = {
                row[1] for row in con.execute(
                    f"PRAGMA table_info({self.table})"
                ).fetchall()
            }
            if "asset_class" not in columns:
                con.execute(
                    f"ALTER TABLE {self.table} ADD COLUMN "
                    "asset_class TEXT NOT NULL DEFAULT 'CRYPTO'"
                )
            if "adjusted" not in columns:
                con.execute(
                    f"ALTER TABLE {self.table} ADD COLUMN "
                    "adjusted INTEGER NOT NULL DEFAULT 0"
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
            bar.asset_class,
            int(bar.adjusted),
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
            asset_class=row["asset_class"],
            adjusted=bool(row["adjusted"]),
        )

    def save_in_connection(self, con, bars: list, source: str = "") -> int:
        """Upsert usando uma conexao/transacao fornecida pelo chamador.

        Permite que ingestao e checkpoint sejam confirmados atomicamente.
        O chamador e responsavel pelo ciclo de vida e commit da conexao.
        """
        if not isinstance(bars, (list, tuple)):
            raise ContractError("bars deve ser list ou tuple")
        if not isinstance(source, str):
            raise ContractError("source deve ser texto")
        if not bars:
            return 0
        if any(not isinstance(bar, Bar) for bar in bars):
            raise ContractError("CandleStore aceita somente Bar validado")
        sql = (
            f"INSERT INTO {self.table} "
            "(symbol, timeframe, open_time, open, high, low, close, "
            " volume, source, fetched_at, asset_class, adjusted) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(symbol, timeframe, open_time) DO UPDATE SET "
            "open=excluded.open, high=excluded.high, low=excluded.low, "
            "close=excluded.close, volume=excluded.volume, "
            "source=excluded.source, fetched_at=excluded.fetched_at, "
            "asset_class=excluded.asset_class, adjusted=excluded.adjusted"
        )
        rows = [self._to_row(bar, source) for bar in bars]
        con.executemany(sql, rows)
        return len(rows)

    def save(self, bars: list, source: str = "") -> int:
        """Upsert das barras; retorna a quantidade gravada."""
        try:
            with self.db.connect() as con:
                return self.save_in_connection(con, bars, source)
        except (StorageError, ContractError):
            raise
        except Exception as exc:  # pragma: no cover - defesa
            raise StorageError(f"Falha ao gravar candles: {exc}") from exc

    def load(
        self,
        symbol: str,
        timeframe: str,
        start_ms: int | None = None,
        end_ms: int | None = None,
        limit: int | None = None,
    ) -> list:
        """Carrega barras em ordem cronologica (ascendente)."""
        if not isinstance(symbol, str) or not symbol.strip():
            raise ContractError("symbol deve ser texto nao-vazio")
        if not isinstance(timeframe, str) or not timeframe.strip():
            raise ContractError("timeframe deve ser texto nao-vazio")
        for name, value in (("start_ms", start_ms), ("end_ms", end_ms)):
            if value is not None:
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ContractError(f"{name} deve ser inteiro")
                if value < 0:
                    raise ContractError(f"{name} deve ser >= 0")
        if (start_ms is not None and end_ms is not None
                and start_ms > end_ms):
            raise ContractError("start_ms nao pode ser maior que end_ms")
        if limit is not None and (
            isinstance(limit, bool) or not isinstance(limit, int) or limit < 1
        ):
            raise ContractError("limit deve ser inteiro >= 1")
        clauses = ["symbol = ?", "timeframe = ?"]
        params: list = [symbol, timeframe]
        if start_ms is not None:
            clauses.append("open_time >= ?")
            params.append(start_ms)
        if end_ms is not None:
            clauses.append("open_time <= ?")
            params.append(end_ms)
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
            if not isinstance(symbol, str) or not symbol.strip():
                raise ContractError("symbol deve ser texto nao-vazio")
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
