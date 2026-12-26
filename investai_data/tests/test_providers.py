"""Testes do registry, pipeline de build_result e DataService."""

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.errors import ProviderError, ValidationError
from investai_core.storage import Database
from investai_data.candles import CandleStore
from investai_data.provider import (
    MarketDataProvider,
    ProviderRegistry,
    build_result,
)
from investai_data.service import DataService, default_registry
from investai_data.sources.synthetic import SyntheticSource

UTC = timezone.utc
END = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)

VALID_ROW = {
    "open_time_ms": 1_700_000_000_000,
    "open": 100.0,
    "high": 110.0,
    "low": 95.0,
    "close": 105.0,
    "volume": 1000.0,
}


class FaultySource(MarketDataProvider):
    """Fonte de teste que emite linhas mistas (validas + invalidas)."""

    name = "faulty"
    asset_class = "CRYPTO"
    simulated = True

    def fetch_rows(self, symbol, timeframe, *, limit=100, end_time=None):
        good = dict(VALID_ROW)
        no_volume = dict(VALID_ROW)
        del no_volume["volume"]
        nan_close = dict(VALID_ROW, close=float("nan"))
        dup = dict(VALID_ROW)
        return [
            good,
            no_volume,
            nan_close,
            dup,  # duplicata exata da primeira
            "nao sou dict",
        ]


class TestProviderRegistry(unittest.TestCase):
    def test_register_get_names(self):
        registry = ProviderRegistry()
        registry.register(SyntheticSource())
        self.assertEqual(registry.names(), ["synthetic"])
        self.assertIsInstance(
            registry.get("synthetic"), SyntheticSource
        )

    def test_duplicate_rejected(self):
        registry = ProviderRegistry()
        registry.register(SyntheticSource())
        with self.assertRaises(ValueError):
            registry.register(SyntheticSource())

    def test_unknown_provider(self):
        registry = ProviderRegistry()
        with self.assertRaises(KeyError):
            registry.get("goldman")

    def test_non_provider_rejected(self):
        registry = ProviderRegistry()
        with self.assertRaises(TypeError):
            registry.register(object())

    def test_default_registry_has_all_sources(self):
        registry = default_registry()
        self.assertEqual(
            registry.names(), ["binance", "kucoin", "synthetic"]
        )


class TestBuildResult(unittest.TestCase):
    def test_rejects_invalid_with_reasons(self):
        result = build_result(
            source="faulty",
            rows=FaultySource().fetch_rows("X", "1h"),
            symbol="BTCUSDT",
            timeframe="1h",
            asset_class="CRYPTO",
        )
        self.assertEqual(result.stats["received"], 5)
        self.assertEqual(result.stats["accepted"], 1)
        self.assertEqual(result.stats["rejected"], 4)
        # duplicata exata contabilizada e removida
        self.assertEqual(result.stats["duplicate_dropped"], 1)
        reasons = result.stats["reasons"]
        self.assertEqual(reasons.get("MISSING_FIELD"), 1)
        self.assertEqual(reasons.get("NON_FINITE"), 1)
        self.assertEqual(reasons.get("NOT_A_DICT"), 1)
        self.assertEqual(sum(reasons.values()), 3)

    def test_empty_rows(self):
        result = build_result("vazio", [], "BTCUSDT", "1h", "CRYPTO")
        self.assertEqual(result.accepted, 0)
        self.assertEqual(result.stats["rejected"], 0)


class TestDataService(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.registry = ProviderRegistry()
        self.registry.register(SyntheticSource(seed=7))
        self.store = CandleStore(Database(Path(self.tmp.name) / "c.db"))
        self.service = DataService(self.registry, self.store)

    def tearDown(self):
        self.tmp.cleanup()

    def test_fetch_synthetic_is_persisted(self):
        result = self.service.fetch(
            "synthetic", "BTCUSDT", "1h", limit=24, end_time=END
        )
        self.assertEqual(result.accepted, 24)
        self.assertTrue(result.stats["simulated"])
        self.assertEqual(result.stats["persisted"], 24)
        self.assertEqual(self.store.count("BTCUSDT"), 24)

    def test_fetch_orders_ascending(self):
        result = self.service.fetch(
            "synthetic", "BTCUSDT", "1h", limit=10, end_time=END
        )
        times = [b.open_time for b in result.bars]
        self.assertEqual(times, sorted(times))

    def test_fetch_without_store(self):
        service = DataService(self.registry, None)
        result = service.fetch(
            "synthetic", "BTCUSDT", "1h", limit=5, end_time=END
        )
        self.assertEqual(result.accepted, 5)
        self.assertNotIn("persisted", result.stats)

    def test_fetch_unknown_source(self):
        with self.assertRaises(KeyError):
            self.service.fetch("ouro", "BTCUSDT", "1h")

    def test_cached_requires_store(self):
        service = DataService(self.registry, None)
        with self.assertRaises(RuntimeError):
            service.cached("BTCUSDT", "1h")

    def test_cached_reads_from_store(self):
        self.service.fetch(
            "synthetic", "BTCUSDT", "1h", limit=6, end_time=END
        )
        cached = self.service.cached("BTCUSDT", "1h")
        self.assertEqual(len(cached), 6)

    def test_provider_error_propagates(self):
        class BrokenSource(MarketDataProvider):
            name = "broken"
            simulated = True

            def fetch_rows(self, *a, **k):
                raise ProviderError("rede caiu")

        registry = ProviderRegistry()
        registry.register(BrokenSource())
        service = DataService(registry, None)
        with self.assertRaises(ProviderError):
            service.fetch("broken", "BTCUSDT", "1h")


if __name__ == "__main__":
    unittest.main(verbosity=2)
