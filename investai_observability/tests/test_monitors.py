import unittest
from datetime import datetime, timedelta, timezone

from investai_core.contracts import Bar
from investai_observability import (
    DataMonitor, ModelMonitor, MonitorStatus, RiskMonitor,
    Severity, population_stability_index,
)


NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)


def make_bars(count=5, *, start=None, step=timedelta(hours=1), symbol="BTCUSDT", timeframe="1h"):
    start = start or (NOW - count * step)
    return [Bar(symbol, timeframe, start + i * step, 100, 102, 99, 101, 10) for i in range(count)]


class TestDataMonitor(unittest.TestCase):
    def test_fresh_valid_batch_is_ok(self):
        result = DataMonitor().evaluate(make_bars(), timeframe="1h", now=NOW)
        self.assertEqual(result.status, MonitorStatus.OK)
        self.assertEqual(result.metrics["bar_count"], 5)

    def test_stale_batch_is_critical(self):
        bars = make_bars(start=NOW - timedelta(days=2))
        result = DataMonitor().evaluate(bars, timeframe="1h", now=NOW)
        self.assertEqual(result.status, MonitorStatus.CRITICAL)
        self.assertIn("DATA_STALE", [item.code for item in result.findings])

    def test_empty_and_invalid_batches_fail_closed(self):
        monitor = DataMonitor()
        self.assertEqual(monitor.evaluate([], timeframe="1h", now=NOW).status, MonitorStatus.CRITICAL)
        self.assertEqual(monitor.evaluate([object()], timeframe="1h", now=NOW).status, MonitorStatus.CRITICAL)

    def test_duplicates_out_of_order_and_mixed_symbols_detected(self):
        bars = make_bars()
        invalid = [bars[0], bars[2], bars[1]]
        result = DataMonitor().evaluate(invalid, timeframe="1h", now=NOW)
        self.assertIn("DATA_SEQUENCE_INVALID", [item.code for item in result.findings])
        mixed = make_bars() + [make_bars(symbol="ETHUSDT")[-1]]
        mixed_result = DataMonitor().evaluate(mixed, timeframe="1h", now=NOW)
        self.assertEqual(mixed_result.status, MonitorStatus.CRITICAL)

    def test_price_and_volume_outliers_are_flagged_not_removed(self):
        start = NOW - timedelta(hours=30)
        bars = []
        for index in range(25):
            close = 100.0 if index < 24 else 150.0
            volume = 10.0 if index < 24 else 500.0
            bars.append(Bar("BTCUSDT", "1h", start + timedelta(hours=index),
                            100, max(102, close), min(99, close), close, volume))
        result = DataMonitor().evaluate(bars, timeframe="1h", now=NOW)
        codes = {item.code for item in result.findings}
        self.assertIn("DATA_PRICE_OUTLIER", codes)
        self.assertIn("DATA_VOLUME_OUTLIER", codes)
        self.assertEqual(result.metrics["bar_count"], len(bars))

    def test_future_candle_timestamp_is_critical(self):
        future = make_bars(start=NOW + timedelta(hours=2))
        result = DataMonitor().evaluate(future, timeframe="1h", now=NOW)
        self.assertIn("DATA_FUTURE_TIMESTAMP", [item.code for item in result.findings])

    def test_optional_gap_and_rejection_rate_alerts(self):
        bars = make_bars(step=timedelta(hours=3))
        result = DataMonitor(detect_gaps=True).evaluate(
            bars, timeframe="1h", now=NOW,
            fetch_stats={"received": 100, "rejected": 25},
        )
        codes = {item.code for item in result.findings}
        self.assertIn("DATA_GAPS", codes)
        self.assertIn("DATA_REJECTION_HIGH", codes)
        self.assertEqual(result.status, MonitorStatus.CRITICAL)

    def test_invalid_fetch_stats_report_warning(self):
        result = DataMonitor().evaluate(make_bars(), timeframe="1h", now=NOW,
                                        fetch_stats={"received": -1, "rejected": 2})
        self.assertIn("DATA_STATS_INVALID", [item.code for item in result.findings])


class TestRiskMonitor(unittest.TestCase):
    def test_assessed_consultative_result_is_ok(self):
        item = {"status": "ASSESSED", "policy_hash": "a" * 64,
                "authorization_issued": False, "execution": "DISABLED"}
        result = RiskMonitor().evaluate([item], now=NOW)
        self.assertEqual(result.status, MonitorStatus.OK)

    def test_not_assessed_and_missing_hash_are_critical(self):
        result = RiskMonitor().evaluate([
            {"status": "NOT_ASSESSED", "reason_code": "stale"},
            {"status": "ASSESSED", "authorization_issued": False, "execution": "DISABLED"},
        ], now=NOW)
        self.assertEqual(result.status, MonitorStatus.CRITICAL)
        self.assertEqual(result.metrics["not_assessed_count"], 1)
        self.assertIn("RISK_POLICY_HASH_MISSING", [item.code for item in result.findings])

    def test_authority_breach_is_checked_even_when_not_applicable(self):
        result = RiskMonitor().evaluate([
            {"status": "NOT_ASSESSED", "applicable": False,
             "authorization_issued": True, "execution": "DISABLED"},
        ], now=NOW)
        self.assertIn("RISK_AUTHORITY_BOUNDARY_BREACH", [item.code for item in result.findings])

    def test_authority_breach_is_critical(self):
        result = RiskMonitor().evaluate([
            {"status": "ASSESSED", "policy_hash": "a" * 64,
             "authorization_issued": True, "execution": "ENABLED"},
        ], now=NOW)
        self.assertIn("RISK_AUTHORITY_BOUNDARY_BREACH", [item.code for item in result.findings])

    def test_empty_assessment_set_is_unknown_not_healthy(self):
        result = RiskMonitor().evaluate([], now=NOW)
        self.assertEqual(result.status, MonitorStatus.UNKNOWN)

    def test_blocked_is_warning_not_authorization(self):
        result = RiskMonitor().evaluate([{"status": "BLOCKED", "authorization_issued": False,
                                         "execution": "DISABLED", "violations": ["sector"]}], now=NOW)
        self.assertEqual(result.status, MonitorStatus.WARNING)

    def test_stale_snapshot_is_detected(self):
        result = RiskMonitor(max_snapshot_age_seconds=30).evaluate([
            {"status": "ASSESSED", "policy_hash": "b" * 64,
             "snapshot_age_seconds": 100, "authorization_issued": False,
             "execution": "DISABLED"},
        ], now=NOW)
        self.assertIn("RISK_SNAPSHOT_STALE", [item.code for item in result.findings])


class TestModelMonitor(unittest.TestCase):
    def test_degraded_prediction_quality_detected(self):
        predictions = [0.01] * 40
        realized = [0.01] * 20 + [-0.10, -0.10] * 10
        result = ModelMonitor(min_observations_per_window=10).evaluate_predictions(
            predictions, realized, now=NOW
        )
        codes = {item.code for item in result.findings}
        self.assertIn("MODEL_ERROR_DEGRADATION", codes)
        self.assertEqual(result.status, MonitorStatus.CRITICAL)

    def test_stable_predictions_are_ok(self):
        predictions = [0.01, -0.01] * 20
        realized = [0.009, -0.009] * 20
        result = ModelMonitor(min_observations_per_window=10).evaluate_predictions(
            predictions, realized, now=NOW
        )
        self.assertEqual(result.status, MonitorStatus.OK)

    def test_insufficient_data_is_unknown(self):
        result = ModelMonitor(min_observations_per_window=10).evaluate_predictions(
            [0.1] * 10, [0.1] * 10, now=NOW
        )
        self.assertEqual(result.status, MonitorStatus.UNKNOWN)

    def test_invalid_predictions_are_critical(self):
        result = ModelMonitor().evaluate_predictions([float("nan")], [0.1], now=NOW)
        self.assertEqual(result.status, MonitorStatus.CRITICAL)

    def test_constant_reference_distribution_shift_is_detected(self):
        result = ModelMonitor(min_observations_per_window=10).evaluate_feature_drift(
            [1.0] * 30, [100.0] * 30, feature_name="constant_feature", now=NOW
        )
        self.assertEqual(result.status, MonitorStatus.CRITICAL)

    def test_feature_drift_and_no_drift(self):
        model = ModelMonitor(min_observations_per_window=10)
        reference = [float(index) for index in range(100)]
        drift = model.evaluate_feature_drift(reference, [x + 1000 for x in reference],
                                             feature_name="volatility", now=NOW)
        self.assertEqual(drift.status, MonitorStatus.CRITICAL)
        stable = model.evaluate_feature_drift(reference, reference, feature_name="volume", now=NOW)
        self.assertEqual(stable.status, MonitorStatus.OK)

    def test_insufficient_feature_sample_is_unknown(self):
        result = ModelMonitor(min_observations_per_window=10).evaluate_feature_drift(
            [1, 2, 3], [1, 2, 3], feature_name="spread", now=NOW
        )
        self.assertEqual(result.status, MonitorStatus.UNKNOWN)

    def test_population_stability_index_rejects_nonfinite_and_invalid_epsilon(self):
        with self.assertRaises(ValueError):
            population_stability_index([1, 2], [1, float("inf")])
        with self.assertRaises(ValueError):
            population_stability_index([1, 2], [1, 2], epsilon="bad")


    def test_non_iterable_risk_input_is_critical_not_unknown(self):
        result = RiskMonitor().evaluate(123, now=NOW)
        self.assertEqual(result.status, MonitorStatus.CRITICAL)
        self.assertEqual(result.findings[0].code, "RISK_INPUT_INVALID")

    def test_numeric_overflow_is_reported_as_invalid_input(self):
        from investai_observability.monitors import _finite_values
        with self.assertRaises(ValueError):
            _finite_values([10 ** 10000], name="oversized")
        result = ModelMonitor(min_observations_per_window=2).evaluate_predictions(
            [10 ** 10000, 1, 1, 1], [1, 1, 1, 1], now=NOW,
        )
        self.assertEqual(result.status, MonitorStatus.CRITICAL)
        risk = RiskMonitor().evaluate(
            [{"status": "ASSESSED", "policy_hash": "a" * 64,
              "snapshot_age_seconds": 10 ** 10000}], now=NOW,
        )
        self.assertEqual(risk.status, MonitorStatus.CRITICAL)

    def test_monitor_configuration_rejects_unrepresentable_numbers(self):
        with self.assertRaises(ValueError):
            DataMonitor(max_age_intervals=10 ** 10000)
        with self.assertRaises(ValueError):
            ModelMonitor(max_mae_ratio=10 ** 10000)
        with self.assertRaises(ValueError):
            RiskMonitor(max_snapshot_age_seconds=10 ** 10000)



if __name__ == "__main__":
    unittest.main()
