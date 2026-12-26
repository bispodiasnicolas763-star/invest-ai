"""Fuzz deterministico leve dos contratos de candles (sem dependencia externa)."""

import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_data.provider import build_result
from investai_data.validators import check_canonical

BASE = {
    "open_time_ms": 1_700_000_000_000,
    "open": 100.0,
    "high": 110.0,
    "low": 95.0,
    "close": 105.0,
    "volume": 1000.0,
}


class TestCanonicalFuzz(unittest.TestCase):
    def test_seeded_adversarial_values_never_escape_validator(self):
        rng = random.Random(20261225)
        atoms = [
            None, True, False, "", "NaN", "1e309", [], {},
            float("nan"), float("inf"), float("-inf"),
            0, -1, 1, 1.5, 10 ** 5000,
        ]
        rows = []
        for index in range(750):
            row = dict(BASE)
            for _ in range(rng.randint(1, 3)):
                field = rng.choice(tuple(BASE))
                row[field] = rng.choice(atoms)
            if index % 7 == 0:
                row["adjusted"] = rng.choice(atoms)
            rows.append(row)

        for index, row in enumerate(rows):
            with self.subTest(index=index):
                result = check_canonical(row)
                self.assertTrue(result is None or isinstance(result, str))

    def test_build_result_accounts_for_all_adversarial_rows(self):
        rng = random.Random(77)
        atoms = [None, True, "bad", [], {}, float("nan"), float("inf"), 10 ** 5000]
        rows = []
        for index in range(250):
            row = dict(BASE, open_time_ms=BASE["open_time_ms"] + index * 3_600_000)
            row[rng.choice(tuple(BASE))] = rng.choice(atoms)
            rows.append(row)
        result = build_result(
            source="fuzz", rows=rows, symbol="BTCUSDT",
            timeframe="1h", asset_class="CRYPTO",
        )
        self.assertEqual(result.stats["received"], len(rows))
        self.assertEqual(result.stats["accepted"] + result.stats["rejected"], len(rows))
        self.assertEqual(result.accepted, len(result.bars))
        self.assertIsInstance(result.stats["reasons"], dict)


if __name__ == "__main__":
    unittest.main(verbosity=2)
