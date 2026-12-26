"""Ingestao incremental com retry limitado e checkpoint atomico.

O provider atual oferece janela por `limit`/`end_time`, nao cursor universal.
Por isso a ingestao reaproveita uma janela sobreposta: UPSERT torna a repeticao
idempotente e o checkpoint avanca somente depois da persistencia confirmada.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import random
import threading
import time

from investai_core.errors import ContractError, ProviderError, StorageError
from investai_data.service import DataService


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_seconds: float = 0.5
    max_delay_seconds: float = 8.0
    min_interval_seconds: float = 0.0

    def __post_init__(self):
        if (isinstance(self.max_attempts, bool)
                or not isinstance(self.max_attempts, int)
                or self.max_attempts < 1 or self.max_attempts > 10):
            raise ContractError("max_attempts deve ser inteiro entre 1 e 10")
        for name in ("base_delay_seconds", "max_delay_seconds", "min_interval_seconds"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ContractError(f"{name} deve ser numerico")
            if value < 0 or value != value or value == float("inf"):
                raise ContractError(f"{name} deve ser finito e >= 0")
        if self.max_delay_seconds < self.base_delay_seconds:
            raise ContractError("max_delay_seconds deve ser >= base_delay_seconds")


@dataclass(frozen=True)
class IngestionReport:
    source: str
    symbol: str
    timeframe: str
    received: int
    accepted: int
    rejected: int
    persisted: int
    retries: int
    checkpoint_open_time_ms: int | None
    last_success_at: str
    simulated: bool


class IncrementalIngestor:
    """Coleta repetivel e segura; nao envia ordens nem produz sinais."""

    def __init__(self, service: DataService, *, retry_policy=None,
                 sleep=time.sleep, monotonic=time.monotonic,
                 random_fn=random.random):
        if not isinstance(service, DataService):
            raise ContractError("service deve ser DataService")
        if service.store is None:
            raise ContractError("Ingestao incremental exige CandleStore")
        self.service = service
        self.store = service.store
        self.retry_policy = retry_policy or RetryPolicy()
        if not isinstance(self.retry_policy, RetryPolicy):
            raise ContractError("retry_policy deve ser RetryPolicy")
        self._sleep = sleep
        self._monotonic = monotonic
        self._random = random_fn
        self._last_request_by_source = {}
        self._rate_lock = threading.Lock()
        self._init_schema()

    def _init_schema(self):
        with self.store.db.connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS ingestion_checkpoints ("
                "source TEXT NOT NULL, symbol TEXT NOT NULL, "
                "timeframe TEXT NOT NULL, last_open_time_ms INTEGER, "
                "last_success_at TEXT NOT NULL, received INTEGER NOT NULL, "
                "accepted INTEGER NOT NULL, PRIMARY KEY(source, symbol, timeframe))"
            )

    def checkpoint(self, source, symbol, timeframe):
        with self.store.db.connect() as con:
            row = con.execute(
                "SELECT * FROM ingestion_checkpoints "
                "WHERE source=? AND symbol=? AND timeframe=?",
                (source, symbol, timeframe),
            ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def _retryable(error):
        message = str(error).lower()
        transient = (
            "http 429", "http 500", "http 502", "http 503", "http 504",
            "timeout", "timed out", "falha de rede", "connection reset",
            "temporarily unavailable", "try again", "busy", "locked",
        )
        return any(token in message for token in transient)

    def _respect_rate_limit(self, source):
        interval = float(self.retry_policy.min_interval_seconds)
        with self._rate_lock:
            now = self._monotonic()
            next_allowed = self._last_request_by_source.get(source, now)
            wait = max(0.0, next_allowed - now)
            self._last_request_by_source[source] = max(now, next_allowed) + interval
        if wait > 0:
            self._sleep(wait)

    def _fetch_with_retry(self, source, symbol, timeframe, limit, end_time):
        retries = 0
        for attempt in range(self.retry_policy.max_attempts):
            self._respect_rate_limit(source)
            try:
                result = self.service.fetch(
                    source, symbol, timeframe, limit=limit,
                    end_time=end_time, persist=False,
                )
                return result, retries
            except ProviderError as exc:
                if (attempt + 1 >= self.retry_policy.max_attempts
                        or not self._retryable(exc)):
                    raise
                retries += 1
                delay = min(
                    self.retry_policy.max_delay_seconds,
                    self.retry_policy.base_delay_seconds * (2 ** attempt),
                )
                # Jitter somente reduz sincronizacao entre clientes; limitado
                # a 25% do atraso e reproduzivel por injecao em testes.
                delay += delay * 0.25 * max(0.0, min(1.0, self._random()))
                self._sleep(min(self.retry_policy.max_delay_seconds, delay))
        raise AssertionError("unreachable")

    def sync(self, source, symbol, timeframe, *, limit=500, end_time=None):
        if not isinstance(source, str) or not source.strip():
            raise ContractError("source deve ser texto nao-vazio")
        if not isinstance(symbol, str) or not symbol.strip():
            raise ContractError("symbol deve ser texto nao-vazio")
        if not isinstance(timeframe, str) or not timeframe.strip():
            raise ContractError("timeframe deve ser texto nao-vazio")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 10000:
            raise ContractError("limit deve ser inteiro entre 1 e 10000")
        if end_time is not None and (
            not isinstance(end_time, datetime) or end_time.tzinfo is None
            or end_time.utcoffset() is None
        ):
            raise ContractError("end_time deve possuir fuso horario")

        result, retries = self._fetch_with_retry(
            source, symbol, timeframe, limit, end_time
        )
        bars = list(result.bars)
        latest_ms = max(
            (int(bar.open_time.timestamp() * 1000) for bar in bars),
            default=None,
        )
        success_at = datetime.now(timezone.utc).isoformat()
        # Candles e checkpoint compartilham a mesma transacao. Se houver crash
        # antes do commit, ambos voltam; se repetir, UPSERT torna a coleta segura.
        try:
            with self.store.db.connect() as con:
                con.execute("BEGIN IMMEDIATE")
                old = con.execute(
                    "SELECT last_open_time_ms FROM ingestion_checkpoints "
                    "WHERE source=? AND symbol=? AND timeframe=?",
                    (source, symbol, timeframe),
                ).fetchone()
                previous_ms = old[0] if old else None
                checkpoint_ms = max(
                    (value for value in (previous_ms, latest_ms) if value is not None),
                    default=None,
                )
                persisted = self.store.save_in_connection(
                    con, bars, source=source
                )
                con.execute(
                    "INSERT INTO ingestion_checkpoints "
                    "(source,symbol,timeframe,last_open_time_ms,last_success_at,received,accepted) "
                    "VALUES (?,?,?,?,?,?,?) "
                    "ON CONFLICT(source,symbol,timeframe) DO UPDATE SET "
                    "last_open_time_ms=excluded.last_open_time_ms, "
                    "last_success_at=excluded.last_success_at, "
                    "received=excluded.received, accepted=excluded.accepted",
                    (source, symbol, timeframe, checkpoint_ms, success_at,
                     int(result.stats.get("received", 0)), len(bars)),
                )
        except StorageError:
            raise
        except Exception as exc:
            raise StorageError(f"Falha ao persistir ingestao/checkpoint: {exc}") from exc

        return IngestionReport(
            source=source, symbol=symbol, timeframe=timeframe,
            received=int(result.stats.get("received", 0)),
            accepted=len(bars), rejected=int(result.stats.get("rejected", 0)),
            persisted=persisted, retries=retries,
            checkpoint_open_time_ms=checkpoint_ms,
            last_success_at=success_at,
            simulated=bool(result.stats.get("simulated", False)),
        )
