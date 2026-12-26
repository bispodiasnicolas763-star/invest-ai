"""Testes do investai_core.contracts — Bar e contratos de dominio."""

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.contracts import (
    AssetClass,
    Bar,
    Timeframe,
    is_valid_timeframe,
    timeframe_ms,
)
from investai_core.errors import ContractError

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


def make_bar(**overrides):
    data = dict(
        symbol="BTCUSDT",
        timeframe="1h",
        open_time=NOW,
        open=100.0,
        high=110.0,
        low=95.0,
        close=105.0,
        volume=1000.0,
    )
    data.update(overrides)
    return Bar(**data)


class TestBar(unittest.TestCase):
    def test_valid_bar(self):
        bar = make_bar()
        self.assertEqual(bar.symbol, "BTCUSDT")
        self.assertEqual(bar.asset_class, AssetClass.CRYPTO.value)

    def test_empty_symbol_rejected(self):
        with self.assertRaises(ContractError):
            make_bar(symbol="   ")

    def test_naive_datetime_rejected(self):
        with self.assertRaises(ContractError):
            make_bar(open_time=datetime(2026, 12, 22, 12, 0))


    def test_datetime_with_invalid_tzinfo_rejected(self):
        class InvalidDatetime(datetime):
            def utcoffset(self):
                return None

        invalid = InvalidDatetime(
            2026, 12, 22, 12, 0, tzinfo=timezone.utc
        )
        with self.assertRaises(ContractError):
            make_bar(open_time=invalid)

    def test_invalid_timeframe_rejected(self):
        with self.assertRaises(ContractError):
            make_bar(timeframe="3m")

    def test_non_finite_price_rejected(self):
        with self.assertRaises(ContractError):
            make_bar(close=float("nan"))
        with self.assertRaises(ContractError):
            make_bar(open=float("inf"))

    def test_negative_price_rejected(self):
        with self.assertRaises(ContractError):
            make_bar(low=-1.0)

    def test_high_below_low_rejected(self):
        with self.assertRaises(ContractError):
            make_bar(high=90.0, low=95.0)

    def test_close_outside_range_rejected(self):
        with self.assertRaises(ContractError):
            make_bar(close=120.0)  # > high
        with self.assertRaises(ContractError):
            make_bar(close=90.0)  # < low

    def test_negative_volume_rejected(self):
        with self.assertRaises(ContractError):
            make_bar(volume=-5.0)

    def test_open_outside_range_rejected(self):
        with self.assertRaises(ContractError):
            make_bar(open=120.0)

    def test_huge_integer_rejected_as_contract_error(self):
        with self.assertRaises(ContractError):
            make_bar(close=10 ** 10_000)

    def test_adjusted_must_be_boolean(self):
        with self.assertRaises(ContractError):
            make_bar(adjusted=1)

    def test_invalid_asset_class_rejected(self):
        with self.assertRaises(ContractError):
            make_bar(asset_class="DINHO")

    def test_frozen(self):
        bar = make_bar()
        with self.assertRaises(Exception):
            bar.close = 1.0


class TestTimeframes(unittest.TestCase):
    def test_timeframe_ms(self):
        self.assertEqual(timeframe_ms("1m"), 60_000)
        self.assertEqual(timeframe_ms("1d"), 86_400_000)
        self.assertEqual(timeframe_ms("1w"), 604_800_000)

    def test_timeframe_ms_invalid(self):
        with self.assertRaises(ContractError):
            timeframe_ms("7m")

    def test_enum_matches_mapping(self):
        for member in Timeframe:
            self.assertTrue(is_valid_timeframe(member.value))
            self.assertEqual(
                timeframe_ms(member.value),
                timeframe_ms(str(member.value)),
            )

    def test_is_valid(self):
        self.assertTrue(is_valid_timeframe("4h"))
        self.assertFalse(is_valid_timeframe("2h"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
