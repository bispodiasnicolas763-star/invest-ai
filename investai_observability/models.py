"""Contratos imutaveis da camada de observabilidade."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import json
import math
import re
from typing import Any


_COMPONENT_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
_METRIC_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")
_CODE_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")


def _validate_timestamp(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field_name} obrigatorio")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field_name} deve ser ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field_name} deve conter fuso horario")


def _validate_json_dict(value: dict, field_name: str) -> None:
    try:
        encoded = json.dumps(value, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise ValueError(f"{field_name} deve conter JSON finito e aciclico") from exc
    if len(encoded) > 1_000_000:
        raise ValueError(f"{field_name} excede 1 MB")


class MonitorStatus(str, Enum):
    OK = "OK"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"
    UNKNOWN = "UNKNOWN"


class Severity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


@dataclass(frozen=True)
class MonitorFinding:
    code: str
    severity: Severity
    title: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)
    dedupe_key: str | None = None

    def __post_init__(self):
        if not isinstance(self.code, str) or not _CODE_RE.fullmatch(self.code):
            raise ValueError("finding.code deve ter 1-100 caracteres permitidos")
        if not isinstance(self.severity, Severity):
            raise ValueError("finding.severity invalida")
        if not isinstance(self.title, str) or not self.title.strip() or len(self.title) > 250:
            raise ValueError("finding.title deve ter 1-250 caracteres")
        if not isinstance(self.message, str) or not self.message or len(self.message) > 2000:
            raise ValueError("finding.message deve ter 1-2000 caracteres")
        if not isinstance(self.details, dict):
            raise ValueError("finding.details deve ser dict")
        _validate_json_dict(self.details, "finding.details")
        if self.dedupe_key is not None and (
            not isinstance(self.dedupe_key, str) or not self.dedupe_key.strip()
            or len(self.dedupe_key) > 200
        ):
            raise ValueError("finding.dedupe_key invalida")

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "severity": self.severity.value,
            "title": self.title,
            "message": self.message,
            "details": dict(self.details),
            "dedupe_key": self.dedupe_key,
        }


@dataclass(frozen=True)
class MonitorResult:
    component: str
    status: MonitorStatus
    checked_at: str
    summary: str
    metrics: dict[str, float | int | str | bool | None] = field(default_factory=dict)
    findings: tuple[MonitorFinding, ...] = ()

    def __post_init__(self):
        if not isinstance(self.component, str) or not _COMPONENT_RE.fullmatch(self.component):
            raise ValueError("component deve conter 1-80 caracteres permitidos")
        if not isinstance(self.status, MonitorStatus):
            raise ValueError("status deve ser MonitorStatus")
        _validate_timestamp(self.checked_at, "checked_at")
        if not isinstance(self.summary, str):
            raise ValueError("summary deve ser texto")
        if not isinstance(self.metrics, dict):
            raise ValueError("metrics deve ser dict")
        for name, value in self.metrics.items():
            if not isinstance(name, str) or not _METRIC_RE.fullmatch(name):
                raise ValueError("metrics contem nome invalido")
            if value is not None and not isinstance(value, (str, bool, int, float)):
                raise ValueError("metrics contem valor nao escalar")
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError("metrics contem valor nao finito")
        _validate_json_dict(self.metrics, "metrics")
        if not isinstance(self.findings, tuple) or any(
            not isinstance(item, MonitorFinding) for item in self.findings
        ):
            raise ValueError("findings deve ser tupla de MonitorFinding")

    def to_dict(self) -> dict:
        return {
            "component": self.component,
            "status": self.status.value,
            "checked_at": self.checked_at,
            "summary": self.summary,
            "metrics": dict(self.metrics),
            "findings": [item.to_dict() for item in self.findings],
        }


@dataclass(frozen=True)
class DiagnosticReport:
    checked_at: str
    status: MonitorStatus
    checks: tuple[dict, ...]
    recommendations: tuple[str, ...]

    def __post_init__(self):
        _validate_timestamp(self.checked_at, "checked_at")
        if not isinstance(self.status, MonitorStatus):
            raise ValueError("status deve ser MonitorStatus")
        if not isinstance(self.checks, tuple) or any(not isinstance(item, dict) for item in self.checks):
            raise ValueError("checks deve ser tupla de dict")
        for item in self.checks:
            _validate_json_dict(item, "checks")
        if not isinstance(self.recommendations, tuple) or any(
            not isinstance(item, str) for item in self.recommendations
        ):
            raise ValueError("recommendations deve ser tupla de texto")

    def to_dict(self) -> dict:
        return {
            "checked_at": self.checked_at,
            "status": self.status.value,
            "checks": [dict(item) for item in self.checks],
            "recommendations": list(self.recommendations),
        }


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
