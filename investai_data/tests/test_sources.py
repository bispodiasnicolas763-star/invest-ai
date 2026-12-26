"""Testes dos adaptadores (mapeamentos, falha de rede, sintetico)."""

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.errors import ProviderError, ValidationError
from investai_data.sources import binance as binance_mod
from investai_data.sources import kucoin as kucoin_mod
from investai_data.sources import _http as http_mod
from investai_data.sources._http import get_json
from investai_data.sources.binance import BinanceRestSource
from investai_data.sources.kucoin import KuCoinRestSource
from investai_data.sources.synthetic import SyntheticSource

UTC = timezone.utc
END = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


class TestHttpTransport(unittest.TestCase):
    def test_get_json_success_encodes_params_and_skips_none(self):
        response = MagicMock()
        response.status = 200
        response.read.return_value = b'{"ok": true}'
        response.__enter__.return_value = response
        with patch.object(http_mod, "urlopen", return_value=response) as open_mock:
            result = get_json("https://example.test/candles", {"symbol": "BTC USDT", "skip": None})
        self.assertEqual(result, {"ok": True})
        request = open_mock.call_args.args[0]
        self.assertIn("symbol=BTC+USDT", request.full_url)
        self.assertNotIn("skip", request.full_url)
        self.assertEqual(request.get_header("User-agent"), http_mod.USER_AGENT)

    def test_get_json_rejects_non_200_response(self):
        response = MagicMock()
        response.status = 503
        response.__enter__.return_value = response
        with patch.object(http_mod, "urlopen", return_value=response):
            with self.assertRaises(ProviderError):
                get_json("https://example.test/candles")

    def test_get_json_closes_http_error_response(self):
        response_file = MagicMock()
        error = HTTPError(
            "https://example.test/candles", 429, "limited", {}, response_file
        )
        with patch.object(http_mod, "urlopen", side_effect=error):
            with self.assertRaisesRegex(ProviderError, "HTTP 429"):
                get_json("https://example.test/candles")
        response_file.close.assert_called_once_with()

    def test_get_json_http_timeout_and_invalid_json(self):
        error = HTTPError("https://example.test", 429, "limited", {}, None)
        original_close = error.close
        with patch.object(error, "close", wraps=original_close) as close_mock:
            with patch.object(http_mod, "urlopen", side_effect=error):
                with self.assertRaises(ProviderError):
                    get_json("https://example.test")
            close_mock.assert_called_once_with()
        with patch.object(http_mod, "urlopen", side_effect=TimeoutError("slow")):
            with self.assertRaises(ProviderError):
                get_json("https://example.test")
        response = MagicMock()
        response.status = 200
        response.read.return_value = b"not-json"
        response.__enter__.return_value = response
        with patch.object(http_mod, "urlopen", return_value=response):
            with self.assertRaises(ProviderError):
                get_json("https://example.test")


class TestKuCoinAdapter(unittest.TestCase):
    def test_symbol_conversion(self):
        self.assertEqual(kucoin_mod.to_kucoin_symbol("BTCUSDT"), "BTC-USDT")
        self.assertEqual(kucoin_mod.to_kucoin_symbol("ethusdc"), "ETH-USDC")
        self.assertEqual(
            kucoin_mod.to_kucoin_symbol("BTC-USDT"), "BTC-USDT"
        )

    def test_unsupported_symbol(self):
        with self.assertRaises(ValidationError):
            kucoin_mod.to_kucoin_symbol("BTC")

    def test_timeframe_conversion(self):
        self.assertEqual(kucoin_mod.to_kucoin_type("1h"), "1hour")
        self.assertEqual(kucoin_mod.to_kucoin_type("1w"), "1week")
        with self.assertRaises(ValidationError):
            kucoin_mod.to_kucoin_type("7h")

    def test_kline_mapping(self):
        # [openTime(seg), open, close, high, low, volume, turnover]
        raw = [1_700_000_000, "100.0", "105.0", "110.0", "95.0", "50.0",
               "5250.0"]
        row = kucoin_mod.kline_to_canonical(raw)
        self.assertEqual(row["open_time_ms"], 1_700_000_000_000)
        self.assertEqual(row["open"], 100.0)
        self.assertEqual(row["close"], 105.0)
        self.assertEqual(row["high"], 110.0)
        self.assertEqual(row["low"], 95.0)
        self.assertEqual(row["volume"], 50.0)

    def test_bad_payload(self):
        with self.assertRaises(ValidationError):
            kucoin_mod.kline_to_canonical(["curto"])


class TestBinanceAdapter(unittest.TestCase):
    def test_interval_conversion(self):
        self.assertEqual(binance_mod.to_binance_interval("1h"), "1h")
        self.assertEqual(binance_mod.to_binance_interval("1w"), "1w")
        with self.assertRaises(ValidationError):
            binance_mod.to_binance_interval("3h")

    def test_kline_mapping(self):
        # [openTime(ms), open, high, low, close, volume, closeTime, ...]
        raw = [1_700_000_000_000, "100.0", "110.0", "95.0", "105.0",
               "50.0", 1_700_000_059_999]
        row = binance_mod.kline_to_canonical(raw)
        self.assertEqual(row["open_time_ms"], 1_700_000_000_000)
        self.assertEqual(row["high"], 110.0)
        self.assertEqual(row["low"], 95.0)
        self.assertEqual(row["close"], 105.0)

    def test_bad_payload(self):
        with self.assertRaises(ValidationError):
            binance_mod.kline_to_canonical({"nao": "e lista"})


class TestOfflineBehavior(unittest.TestCase):
    """Sem rede: provider levanta ProviderError — nunca inventa dados."""

    def test_get_json_network_failure_raises(self):
        with patch(
            "investai_data.sources._http.urlopen",
            side_effect=URLError("sem rede"),
        ):
            with self.assertRaises(ProviderError) as ctx:
                get_json("https://exemplo.invalid/x")
            self.assertIn("Falha de rede", str(ctx.exception))

    def test_kucoin_fetch_network_failure(self):
        with patch.object(
            kucoin_mod, "get_json", side_effect=ProviderError("offline")
        ):
            with self.assertRaises(ProviderError):
                KuCoinRestSource().fetch_rows("BTCUSDT", "1h", limit=5)

    def test_binance_fetch_network_failure(self):
        with patch.object(
            binance_mod, "get_json", side_effect=ProviderError("offline")
        ):
            with self.assertRaises(ProviderError):
                BinanceRestSource().fetch_rows("BTCUSDT", "1h", limit=5)

    def test_binance_unexpected_payload(self):
        with patch.object(
            binance_mod, "get_json", return_value={"code": -1121}
        ):
            with self.assertRaises(ProviderError):
                BinanceRestSource().fetch_rows("BTCUSDT", "1h")

    def test_kucoin_unexpected_payload(self):
        with patch.object(
            kucoin_mod, "get_json", return_value=[1, 2, 3]
        ):
            with self.assertRaises(ProviderError):
                KuCoinRestSource().fetch_rows("BTCUSDT", "1h")


class TestSyntheticSource(unittest.TestCase):
    def test_deterministic_by_seed(self):
        a = SyntheticSource(seed=5).fetch_rows(
            "BTCUSDT", "1h", limit=10, end_time=END
        )
        b = SyntheticSource(seed=5).fetch_rows(
            "BTCUSDT", "1h", limit=10, end_time=END
        )
        self.assertEqual(a, b)

    def test_different_seeds_differ(self):
        a = SyntheticSource(seed=1).fetch_rows(
            "BTCUSDT", "1h", limit=10, end_time=END
        )
        b = SyntheticSource(seed=2).fetch_rows(
            "BTCUSDT", "1h", limit=10, end_time=END
        )
        self.assertNotEqual(a, b)

    def test_rows_are_valid_canonical(self):
        from investai_data.validators import check_canonical

        rows = SyntheticSource(seed=3).fetch_rows(
            "BTCUSDT", "1h", limit=50, end_time=END
        )
        self.assertEqual(len(rows), 50)
        for row in rows:
            self.assertIsNone(check_canonical(row))

    def test_ascending_and_grid_aligned(self):
        rows = SyntheticSource(seed=3).fetch_rows(
            "BTCUSDT", "1h", limit=24, end_time=END
        )
        times = [r["open_time_ms"] for r in rows]
        self.assertEqual(times, sorted(times))
        step = 3_600_000
        for prev, curr in zip(times, times[1:]):
            self.assertEqual(curr - prev, step)
        # fim alinhado ao grid
        self.assertEqual(times[-1] % step, 0)

    def test_declared_simulated(self):
        source = SyntheticSource()
        self.assertTrue(source.simulated)


if __name__ == "__main__":
    unittest.main(verbosity=2)
