"""Logging estruturado (JSON) com correlation-id por operacao.

Substitui o uso de print em codigo novo. Nao altera o comportamento dos
modulos legados que ainda usam print (fora do escopo desta entrega).
"""

import logging
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from uuid import uuid4

_correlation: ContextVar[str] = ContextVar(
    "investai_correlation", default="-"
)

_STANDARD_RECORD_KEYS = frozenset(
    {
        "name", "msg", "args", "levelname", "levelno", "pathname",
        "filename", "module", "exc_info", "exc_text", "stack_info",
        "lineno", "funcName", "created", "msecs", "relativeCreated",
        "thread", "threadName", "processName", "process", "taskName",
        "message", "asctime",
    }
)


class JsonFormatter(logging.Formatter):
    """Formata cada registro como uma linha JSON."""

    def format(self, record: logging.LogRecord) -> str:
        import json

        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "correlation_id": current_correlation(),
        }

        for key, value in record.__dict__.items():
            if key not in _STANDARD_RECORD_KEYS and not key.startswith("_"):
                payload[key] = value

        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False, default=str)


def setup_logging(level: str = "INFO", stream=None) -> logging.Logger:
    """Configura o logger raiz 'investai' uma unica vez."""
    logger = logging.getLogger("investai")
    logger.setLevel(level)

    if not logger.handlers:
        handler = logging.StreamHandler(stream or sys.stderr)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)

    logger.propagate = False
    return logger


def get_logger(name: str = "investai") -> logging.Logger:
    """Retorna um logger filha sob a raiz 'investai'."""
    if name == "investai" or name.startswith("investai."):
        return logging.getLogger(name)
    return logging.getLogger(f"investai.{name}")


@contextmanager
def correlation(value: str | None = None):
    """Gerencia um correlation-id para todos os logs do bloco."""
    cid = value or uuid4().hex[:12]
    token = _correlation.set(cid)
    try:
        yield cid
    finally:
        _correlation.reset(token)


def current_correlation() -> str:
    return _correlation.get()
