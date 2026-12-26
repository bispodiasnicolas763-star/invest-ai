"""Testes do provider legado sem dependencia HTTP externa."""

import json
import unittest
from io import BytesIO
from unittest.mock import patch

from markets import data_feed


class TestMarketDataFeed(unittest.TestCase):
    def test_fetch_candles_uses_encoded_params_and_standard_library(self):
        response = BytesIO(json.dumps([[1, "1", "2", "0.5", "1.5", "10"]]).encode())
        with patch.object(data_feed, "urlopen", return_value=response) as open_mock:
            rows = data_feed.fetch_candles("btcusdt", "1m", 5)
        self.assertEqual(len(rows), 1)
        request = open_mock.call_args.args[0]
        self.assertIn("symbol=BTCUSDT", request.full_url)
        self.assertIn("interval=1m", request.full_url)
        self.assertIn("limit=5", request.full_url)

    def test_fetch_candles_rejects_invalid_arguments(self):
        for args in (("", "1m", 1), ("BTCUSDT", "3h", 1),
                     ("BTCUSDT", "1m", True), ("BTCUSDT", "1m", 1001)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                data_feed.fetch_candles(*args)

    def test_fetch_candles_wraps_network_and_json_errors(self):
        with patch.object(data_feed, "urlopen", side_effect=TimeoutError("timeout")):
            with self.assertRaises(RuntimeError):
                data_feed.fetch_candles("BTCUSDT")
        with patch.object(data_feed, "urlopen", return_value=BytesIO(b"bad-json")):
            with self.assertRaises(RuntimeError):
                data_feed.fetch_candles("BTCUSDT")

    def test_fetch_candles_rejects_empty_or_wrong_payload(self):
        for payload in (b"[]", b"{}"):
            with self.subTest(payload=payload), patch.object(
                data_feed, "urlopen", return_value=BytesIO(payload)
            ), self.assertRaises(ValueError):
                data_feed.fetch_candles("BTCUSDT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
