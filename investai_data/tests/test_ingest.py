import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.errors import ProviderError, StorageError
from investai_core.storage import Database
from investai_data.candles import CandleStore
from investai_data.ingest import IncrementalIngestor, RetryPolicy
from investai_data.provider import MarketDataProvider, ProviderRegistry
from investai_data.service import DataService

UTC = timezone.utc
BASE = datetime(2026, 12, 20, tzinfo=UTC)


def row(hour, close=100.0):
    return {
        "open_time_ms": int((BASE + timedelta(hours=hour)).timestamp() * 1000),
        "open": close, "high": close + 2, "low": close - 2,
        "close": close, "volume": 10.0,
    }


class MemorySource(MarketDataProvider):
    name = "memory"
    asset_class = "CRYPTO"
    simulated = True

    def __init__(self, rows=None, failures=0, error="HTTP 503 temporario"):
        self.rows = rows if rows is not None else [row(0), row(1), row(2)]
        self.failures = failures
        self.error = error
        self.calls = 0
        self.lock = threading.Lock()

    def fetch_rows(self, symbol, timeframe, *, limit=100, end_time=None):
        with self.lock:
            self.calls += 1
            if self.failures:
                self.failures -= 1
                raise ProviderError(self.error)
        return self.rows[-limit:]


class TestIncrementalIngestor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CandleStore(Database(Path(self.tmp.name) / "market.db"))
        self.registry = ProviderRegistry()
        self.source = MemorySource()
        self.registry.register(self.source)
        self.service = DataService(self.registry, self.store)
        self.sleeps = []
        self.ingestor = IncrementalIngestor(
            self.service, sleep=self.sleeps.append, random_fn=lambda: 0.0
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_sync_persists_and_creates_checkpoint(self):
        report = self.ingestor.sync("memory", "BTCUSDT", "1h", limit=10)
        self.assertEqual((report.received, report.accepted, report.persisted), (3, 3, 3))
        self.assertEqual(report.retries, 0)
        checkpoint = self.ingestor.checkpoint("memory", "BTCUSDT", "1h")
        self.assertEqual(checkpoint["last_open_time_ms"], report.checkpoint_open_time_ms)
        self.assertEqual(self.store.count("BTCUSDT"), 3)

    def test_repeated_sync_is_idempotent(self):
        first = self.ingestor.sync("memory", "BTCUSDT", "1h")
        second = self.ingestor.sync("memory", "BTCUSDT", "1h")
        self.assertEqual(first.checkpoint_open_time_ms, second.checkpoint_open_time_ms)
        self.assertEqual(self.store.count("BTCUSDT"), 3)
        self.assertEqual(second.persisted, 3)  # UPSERT, not row-count delta

    def test_checkpoint_never_moves_backwards(self):
        self.ingestor.sync("memory", "BTCUSDT", "1h")
        self.source.rows = [row(0)]
        report = self.ingestor.sync("memory", "BTCUSDT", "1h")
        self.assertEqual(report.checkpoint_open_time_ms, int((BASE + timedelta(hours=2)).timestamp() * 1000))

    def test_retries_transient_provider_failure(self):
        self.source.failures = 2
        policy = RetryPolicy(max_attempts=3, base_delay_seconds=0.2,
                             max_delay_seconds=1.0)
        ingestor = IncrementalIngestor(
            self.service, retry_policy=policy, sleep=self.sleeps.append,
            random_fn=lambda: 0.0,
        )
        report = ingestor.sync("memory", "BTCUSDT", "1h")
        self.assertEqual(report.retries, 2)
        self.assertEqual(self.sleeps, [0.2, 0.4])

    def test_does_not_retry_permanent_client_error(self):
        self.source.failures = 3
        self.source.error = "HTTP 400 symbol invalido"
        with self.assertRaises(ProviderError):
            self.ingestor.sync("memory", "BTCUSDT", "1h")
        self.assertEqual(self.source.calls, 1)
        self.assertIsNone(self.ingestor.checkpoint("memory", "BTCUSDT", "1h"))

    def test_retry_exhaustion_keeps_checkpoint_absent(self):
        self.source.failures = 5
        with self.assertRaises(ProviderError):
            self.ingestor.sync("memory", "BTCUSDT", "1h")
        self.assertIsNone(self.ingestor.checkpoint("memory", "BTCUSDT", "1h"))

    def test_candles_and_checkpoint_rollback_together(self):
        with patch.object(self.store, "save_in_connection", side_effect=RuntimeError("disk failure")):
            with self.assertRaises(StorageError):
                self.ingestor.sync("memory", "BTCUSDT", "1h")
        self.assertEqual(self.store.count("BTCUSDT"), 0)
        self.assertIsNone(self.ingestor.checkpoint("memory", "BTCUSDT", "1h"))

    def test_concurrent_sync_is_idempotent(self):
        other = IncrementalIngestor(self.service)
        barrier = threading.Barrier(2)
        errors = []

        def run(worker):
            try:
                barrier.wait(timeout=5)
                worker.sync("memory", "BTCUSDT", "1h")
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=run, args=(worker,))
                   for worker in (self.ingestor, other)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        self.assertFalse(errors, errors)
        self.assertEqual(self.store.count("BTCUSDT"), 3)
        self.assertIsNotNone(self.ingestor.checkpoint("memory", "BTCUSDT", "1h"))

    def test_rate_limit_applies_between_attempts(self):
        clock = [0.0]
        def monotonic():
            return clock[0]
        def sleep(seconds):
            self.sleeps.append(seconds)
            clock[0] += seconds
        policy = RetryPolicy(max_attempts=2, base_delay_seconds=0,
                             max_delay_seconds=0, min_interval_seconds=1.0)
        self.source.failures = 1
        ingestor = IncrementalIngestor(
            self.service, retry_policy=policy, sleep=sleep,
            monotonic=monotonic, random_fn=lambda: 0.0,
        )
        report = ingestor.sync("memory", "BTCUSDT", "1h")
        self.assertEqual(report.retries, 1)
        self.assertIn(1.0, self.sleeps)

    def test_validates_arguments(self):
        for limit in (True, 0, -1, 1.5, 10001):
            with self.subTest(limit=limit), self.assertRaises(Exception):
                self.ingestor.sync("memory", "BTCUSDT", "1h", limit=limit)
        with self.assertRaises(Exception):
            self.ingestor.sync("memory", "", "1h")
        with self.assertRaises(Exception):
            self.ingestor.sync(
                "memory", "BTCUSDT", "1h",
                end_time=datetime(2026, 12, 20),
            )

    def test_retry_policy_validation(self):
        for kwargs in (
            {"max_attempts": True}, {"max_attempts": 0},
            {"base_delay_seconds": -1}, {"max_delay_seconds": float("nan")},
            {"max_delay_seconds": 0.1, "base_delay_seconds": 0.2},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(Exception):
                RetryPolicy(**kwargs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
