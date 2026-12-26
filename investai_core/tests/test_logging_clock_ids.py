"""Testes de logging, relogio injetavel e ids (investai_core)."""

import io
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from investai_core.clock import FrozenClock, SystemClock
from investai_core.ids import config_hash, new_id
from investai_core.logging import (
    JsonFormatter,
    correlation,
    current_correlation,
    get_logger,
    setup_logging,
)

UTC = timezone.utc


class TestClock(unittest.TestCase):
    def test_system_clock_is_timezone_aware(self):
        now = SystemClock().now()
        self.assertIsNotNone(now.tzinfo)
        self.assertEqual(now.utcoffset().total_seconds(), 0)

    def test_frozen_clock_requires_tz(self):
        with self.assertRaises(ValueError):
            FrozenClock(datetime(2026, 1, 1))

    def test_frozen_clock_advance(self):
        clock = FrozenClock(datetime(2026, 12, 22, 10, 0, tzinfo=UTC))
        first = clock.now()
        clock.advance(90)
        second = clock.now()
        self.assertEqual((second - first).total_seconds(), 90)

    def test_frozen_clock_set(self):
        clock = FrozenClock(datetime(2026, 1, 1, tzinfo=UTC))
        target = datetime(2027, 6, 1, tzinfo=UTC)
        clock.set(target)
        self.assertEqual(clock.now(), target)


class TestIds(unittest.TestCase):
    def test_new_id_prefix_and_unique(self):
        a, b = new_id("ev"), new_id("ev")
        self.assertTrue(a.startswith("ev_"))
        self.assertNotEqual(a, b)

    def test_new_id_rejects_bad_prefix(self):
        with self.assertRaises(ValueError):
            new_id("")

    def test_config_hash_deterministic(self):
        payload = {"b": 2, "a": 1, "nested": {"z": 1, "y": [1, 2]}}
        reordered = {"nested": {"y": [1, 2], "z": 1}, "a": 1, "b": 2}
        self.assertEqual(config_hash(payload), config_hash(reordered))
        self.assertEqual(len(config_hash(payload)), 64)

    def test_config_hash_changes_on_value(self):
        self.assertNotEqual(
            config_hash({"mode": "SIMULATION"}),
            config_hash({"mode": "OUTRO"}),
        )


class TestLogging(unittest.TestCase):
    def setUp(self):
        """Isola os handlers do logger raiz entre testes."""
        import logging

        root = logging.getLogger("investai")
        self._saved_handlers = root.handlers[:]
        root.handlers = []

    def tearDown(self):
        import logging

        root = logging.getLogger("investai")
        root.handlers = self._saved_handlers

    def test_formatter_emits_json_with_correlation(self):
        stream = io.StringIO()
        logger = setup_logging("INFO", stream=stream)
        with correlation("abc123"):
            logger.info("mensagem de teste", extra={"modulo": "core"})
        line = stream.getvalue().strip().splitlines()[-1]
        payload = json.loads(line)
        self.assertEqual(payload["msg"], "mensagem de teste")
        self.assertEqual(payload["level"], "INFO")
        self.assertEqual(payload["correlation_id"], "abc123")
        self.assertEqual(payload["modulo"], "core")

    def test_correlation_restores_previous(self):
        self.assertEqual(current_correlation(), "-")
        with correlation("x1"):
            self.assertEqual(current_correlation(), "x1")
            with correlation("x2"):
                self.assertEqual(current_correlation(), "x2")
            self.assertEqual(current_correlation(), "x1")
        self.assertEqual(current_correlation(), "-")

    def test_get_logger_namespaces(self):
        logger = get_logger("data")
        self.assertEqual(logger.name, "investai.data")
        self.assertEqual(get_logger("investai").name, "investai")

    def test_setup_logging_single_handler(self):
        setup_logging("INFO", stream=io.StringIO())
        setup_logging("INFO", stream=io.StringIO())
        import logging

        root = logging.getLogger("investai")
        self.assertEqual(len(root.handlers), 1)

    def test_formatter_handles_exception(self):
        stream = io.StringIO()
        logger = setup_logging("INFO", stream=stream)
        try:
            raise KeyError("chave")
        except KeyError:
            logger.exception("falha")
        payload = json.loads(stream.getvalue().strip().splitlines()[-1])
        self.assertIn("exc", payload)
        self.assertIn("KeyError", payload["exc"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
