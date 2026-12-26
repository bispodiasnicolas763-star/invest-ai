"""Monitores de dados, risco de carteira e qualidade de modelos.

Os monitores sao consultivos: emitem findings, nao alteram politicas, dados,
modelos, posicoes ou permissoes de execucao.
"""

from __future__ import annotations

import math
from bisect import bisect_left
from datetime import datetime, timedelta, timezone
from statistics import mean, median
from typing import Iterable, Mapping

from investai_core.contracts import Bar, timeframe_ms
from investai_observability.models import (
    MonitorFinding, MonitorResult, MonitorStatus, Severity, utc_now,
)


def _aware(moment: datetime | None) -> datetime:
    value = moment or utc_now()
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("now deve ser datetime com fuso horario")
    return value.astimezone(timezone.utc)


def _finite_values(values, *, name: str, min_count: int = 1) -> list[float]:
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{name} deve ser uma sequencia numerica")
    result = []
    try:
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} contem valor nao numerico")
            try:
                number = float(value)
            except (OverflowError, TypeError, ValueError) as exc:
                raise ValueError(f"{name} contem valor fora do intervalo numerico") from exc
            if not math.isfinite(number):
                raise ValueError(f"{name} contem valor nao finito")
            result.append(number)
    except TypeError as exc:
        raise ValueError(f"{name} deve ser iteravel") from exc
    if len(result) < min_count:
        raise ValueError(f"{name} exige ao menos {min_count} observacoes")
    return result


class DataMonitor:
    """Avalia frescor e consistencia de um lote OHLCV normalizado."""

    def __init__(self, *, max_age_intervals: float = 3.0,
                 rejected_warning_ratio: float = 0.05,
                 rejected_critical_ratio: float = 0.20,
                 detect_gaps: bool = False, gap_tolerance: float = 1.5,
                 outlier_z_threshold: float = 8.0,
                 min_outlier_samples: int = 20,
                 zero_mad_return_threshold: float = 0.10):
        for name, value in (
            ("max_age_intervals", max_age_intervals),
            ("rejected_warning_ratio", rejected_warning_ratio),
            ("rejected_critical_ratio", rejected_critical_ratio),
            ("gap_tolerance", gap_tolerance),
            ("outlier_z_threshold", outlier_z_threshold),
            ("zero_mad_return_threshold", zero_mad_return_threshold),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                raise ValueError(f"{name} deve ser positivo e finito")
            try:
                finite = math.isfinite(float(value))
            except (OverflowError, TypeError, ValueError):
                finite = False
            if not finite:
                raise ValueError(f"{name} deve ser positivo e finito")
        if rejected_warning_ratio >= rejected_critical_ratio or rejected_critical_ratio > 1:
            raise ValueError("limiares de rejeicao devem satisfazer warning < critical <= 1")
        if (isinstance(min_outlier_samples, bool) or not isinstance(min_outlier_samples, int)
                or min_outlier_samples < 5):
            raise ValueError("min_outlier_samples deve ser inteiro >= 5")
        if not isinstance(detect_gaps, bool):
            raise ValueError("detect_gaps deve ser bool")
        self.max_age_intervals = float(max_age_intervals)
        self.rejected_warning_ratio = float(rejected_warning_ratio)
        self.rejected_critical_ratio = float(rejected_critical_ratio)
        self.detect_gaps = detect_gaps
        self.gap_tolerance = float(gap_tolerance)
        self.outlier_z_threshold = float(outlier_z_threshold)
        self.min_outlier_samples = min_outlier_samples
        self.zero_mad_return_threshold = float(zero_mad_return_threshold)

    def evaluate(self, bars: Iterable[Bar], *, timeframe: str,
                 now: datetime | None = None,
                 fetch_stats: Mapping | None = None,
                 component: str = "DATA") -> MonitorResult:
        checked = _aware(now)
        findings: list[MonitorFinding] = []
        metrics: dict = {"bar_count": 0, "gap_count": 0}
        try:
            interval_ms = timeframe_ms(timeframe)
            interval = interval_ms / 1000.0
            batch = list(bars)
        except Exception as exc:
            return MonitorResult(
                component, MonitorStatus.CRITICAL, checked.isoformat(),
                "Lote de dados ou timeframe invalido.", metrics,
                (MonitorFinding("DATA_INPUT_INVALID", Severity.CRITICAL,
                                "Entrada de dados invalida", str(exc)),),
            )
        metrics["bar_count"] = len(batch)
        if not batch:
            findings.append(MonitorFinding(
                "DATA_EMPTY", Severity.CRITICAL, "Sem dados", "O lote nao contem candles.",
            ))
            return MonitorResult(component, MonitorStatus.CRITICAL, checked.isoformat(),
                                 "Nenhum candle disponivel.", metrics, tuple(findings))

        invalid = []
        previous = None
        symbols = set()
        gaps = 0
        max_gap_seconds = 0.0
        for index, bar in enumerate(batch):
            if not isinstance(bar, Bar):
                invalid.append({"index": index, "reason": "not_a_Bar"})
                continue
            if bar.timeframe != timeframe:
                invalid.append({"index": index, "reason": "timeframe_mismatch"})
            symbols.add(bar.symbol.strip().upper())
            timestamp = bar.open_time.astimezone(timezone.utc)
            if previous is not None:
                delta = (timestamp - previous).total_seconds()
                if delta <= 0:
                    invalid.append({"index": index, "reason": "out_of_order_or_duplicate"})
                elif delta > interval * self.gap_tolerance:
                    gaps += 1
                    max_gap_seconds = max(max_gap_seconds, delta)
            previous = timestamp
        if len(symbols) > 1:
            invalid.append({"reason": "multiple_symbols_in_batch", "symbols": sorted(symbols)[:10]})
        metrics["gap_count"] = gaps
        if gaps:
            metrics["max_gap_seconds"] = max_gap_seconds
            if self.detect_gaps:
                findings.append(MonitorFinding(
                    "DATA_GAPS", Severity.WARNING, "Lacunas temporais detectadas",
                    f"Foram detectadas {gaps} lacunas acima da tolerancia configurada.",
                    {"gap_count": gaps, "max_gap_seconds": max_gap_seconds},
                ))
        if invalid:
            findings.append(MonitorFinding(
                "DATA_SEQUENCE_INVALID", Severity.CRITICAL,
                "Sequencia OHLCV inconsistente",
                "O lote contem candle de timeframe divergente, simbolo misturado, duplicado ou fora de ordem.",
                {"invalid_count": len(invalid), "examples": invalid[:10]},
            ))

        valid_bars = [bar for bar in batch if isinstance(bar, Bar)]
        if len(valid_bars) >= self.min_outlier_samples + 1:
            chronological = sorted(valid_bars, key=lambda item: item.open_time)
            close_returns = [
                math.log(float(right.close) / float(left.close))
                for left, right in zip(chronological, chronological[1:])
            ]
            reference_returns = close_returns[:-1]
            latest_return = close_returns[-1]
            return_center = median(reference_returns)
            return_mad = median(abs(value - return_center) for value in reference_returns)
            if return_mad > 1e-12:
                robust_z = 0.6745 * abs(latest_return - return_center) / return_mad
                if robust_z >= self.outlier_z_threshold:
                    findings.append(MonitorFinding(
                        "DATA_PRICE_OUTLIER", Severity.WARNING,
                        "Variacao de preco potencialmente anomala",
                        "A ultima variacao logaritmica excede o limiar robusto; valide a fonte antes de interpretar como movimento de mercado.",
                        {"last_log_return": latest_return, "median_log_return": return_center,
                         "robust_z": robust_z, "threshold": self.outlier_z_threshold},
                    ))
            elif abs(latest_return - return_center) >= self.zero_mad_return_threshold:
                findings.append(MonitorFinding(
                    "DATA_PRICE_OUTLIER", Severity.WARNING,
                    "Variacao de preco potencialmente anomala",
                    "A serie de referencia tem MAD zero e a ultima variacao ultrapassa o limite absoluto configurado.",
                    {"last_log_return": latest_return, "median_log_return": return_center,
                     "zero_mad_threshold": self.zero_mad_return_threshold},
                ))
            reference_volumes = [float(bar.volume) for bar in chronological[:-1]]
            volume_center = median(reference_volumes)
            if volume_center > 0 and float(chronological[-1].volume) >= volume_center * 10.0:
                findings.append(MonitorFinding(
                    "DATA_VOLUME_OUTLIER", Severity.WARNING,
                    "Volume potencialmente anomalo",
                    "O volume do ultimo candle e pelo menos dez vezes a mediana da janela de referencia.",
                    {"last_volume": float(chronological[-1].volume),
                     "median_volume": volume_center, "multiple": float(chronological[-1].volume) / volume_center},
                ))

        if valid_bars:
            latest = max(valid_bars, key=lambda item: item.open_time)
            latest_open = latest.open_time.astimezone(timezone.utc)
            candle_close = latest_open + timedelta(seconds=interval)
            age = max(0.0, (checked - candle_close).total_seconds())
            if latest_open > checked + timedelta(minutes=5):
                findings.append(MonitorFinding(
                    "DATA_FUTURE_TIMESTAMP", Severity.CRITICAL,
                    "Timestamp de candle no futuro",
                    "O horario de abertura do candle esta mais de cinco minutos no futuro em relacao ao relogio de monitoramento.",
                    {"symbol": latest.symbol, "latest_bar_open": latest_open.isoformat(),
                     "checked_at": checked.isoformat()},
                ))
            max_age = interval * self.max_age_intervals
            metrics["age_seconds"] = age
            metrics["max_age_seconds"] = max_age
            metrics["latest_bar_open"] = latest.open_time.astimezone(timezone.utc).isoformat()
            if age > max_age:
                findings.append(MonitorFinding(
                    "DATA_STALE", Severity.CRITICAL, "Dados desatualizados",
                    f"O ultimo candle fechado esta {age:.1f}s atrasado; limite {max_age:.1f}s.",
                    {"age_seconds": age, "max_age_seconds": max_age,
                     "symbol": latest.symbol, "timeframe": timeframe},
                ))

        if fetch_stats is not None:
            if not isinstance(fetch_stats, Mapping):
                findings.append(MonitorFinding(
                    "DATA_STATS_INVALID", Severity.WARNING,
                    "Estatisticas de coleta invalidas", "fetch_stats nao e um mapeamento.",
                ))
            else:
                received = fetch_stats.get("received")
                rejected = fetch_stats.get("rejected", 0)
                if (isinstance(received, bool) or not isinstance(received, int) or received < 0
                        or isinstance(rejected, bool) or not isinstance(rejected, int)
                        or rejected < 0 or rejected > received):
                    findings.append(MonitorFinding(
                        "DATA_STATS_INVALID", Severity.WARNING,
                        "Estatisticas de coleta inconsistentes",
                        "received/rejected devem ser inteiros nao negativos e rejected <= received.",
                    ))
                elif received:
                    ratio = rejected / received
                    metrics["rejected_ratio"] = ratio
                    if ratio >= self.rejected_critical_ratio:
                        findings.append(MonitorFinding(
                            "DATA_REJECTION_HIGH", Severity.CRITICAL,
                            "Rejeicao elevada de dados",
                            f"{ratio:.1%} dos registros recebidos foram rejeitados.",
                            {"received": received, "rejected": rejected, "ratio": ratio},
                        ))
                    elif ratio >= self.rejected_warning_ratio:
                        findings.append(MonitorFinding(
                            "DATA_REJECTION_ELEVATED", Severity.WARNING,
                            "Rejeicao de dados acima do normal",
                            f"{ratio:.1%} dos registros recebidos foram rejeitados.",
                            {"received": received, "rejected": rejected, "ratio": ratio},
                        ))

        status = _status(findings)
        return MonitorResult(component, status, checked.isoformat(),
                             f"{len(batch)} candles avaliados; {len(findings)} finding(s).",
                             metrics, tuple(findings))


class RiskMonitor:
    """Monitora assessments sem converter consulta em autorizacao."""

    def __init__(self, *, max_snapshot_age_seconds: float = 300.0):
        if (isinstance(max_snapshot_age_seconds, bool)
                or not isinstance(max_snapshot_age_seconds, (int, float))
                or max_snapshot_age_seconds <= 0):
            raise ValueError("max_snapshot_age_seconds deve ser positivo e finito")
        try:
            finite_age_limit = math.isfinite(float(max_snapshot_age_seconds))
        except (OverflowError, TypeError, ValueError):
            finite_age_limit = False
        if not finite_age_limit:
            raise ValueError("max_snapshot_age_seconds deve ser positivo e finito")
        self.max_snapshot_age_seconds = float(max_snapshot_age_seconds)

    def evaluate(self, assessments: Iterable[Mapping], *, now: datetime | None = None,
                 component: str = "RISK") -> MonitorResult:
        checked = _aware(now)
        findings: list[MonitorFinding] = []
        metrics = {"assessment_count": 0, "blocked_count": 0,
                   "not_assessed_count": 0, "assessed_count": 0}
        try:
            items = list(assessments)
        except TypeError:
            findings.append(MonitorFinding(
                "RISK_INPUT_INVALID", Severity.CRITICAL, "Entrada de risco invalida",
                "Assessments precisa ser iteravel.",
            ))
            return MonitorResult(
                component, MonitorStatus.CRITICAL, checked.isoformat(),
                "A entrada de avaliações de risco não é iterável.", metrics,
                tuple(findings),
            )
        metrics["assessment_count"] = len(items)
        if not items:
            return MonitorResult(
                component, MonitorStatus.UNKNOWN, checked.isoformat(),
                "Nenhuma avaliacao de risco disponivel nesta amostra.", metrics, (),
            )
        for index, item in enumerate(items):
            if not isinstance(item, Mapping):
                findings.append(MonitorFinding(
                    "RISK_ASSESSMENT_INVALID", Severity.CRITICAL,
                    "Assessment malformado", f"Assessment {index} nao e mapeamento.",
                    {"index": index},
                ))
                continue
            status = item.get("status")
            key = str(item.get("request_id") or item.get("asset") or index)
            if item.get("authorization_issued") is True or item.get("execution") not in (None, "DISABLED"):
                findings.append(MonitorFinding(
                    "RISK_AUTHORITY_BOUNDARY_BREACH", Severity.CRITICAL,
                    "Violacao da fronteira de autoridade",
                    "A avaliacao consultiva declarou autorizacao ou execucao habilitada.",
                    {"assessment_key": key, "authorization_issued": item.get("authorization_issued"),
                     "execution": item.get("execution")},
                    f"RISK_AUTHORITY_BOUNDARY_BREACH:{key}",
                ))
            if item.get("applicable", True) is False:
                continue
            if status == "ASSESSED":
                metrics["assessed_count"] += 1
                policy_hash = item.get("policy_hash")
                if (not isinstance(policy_hash, str) or len(policy_hash) != 64
                        or any(char not in "0123456789abcdef" for char in policy_hash.lower())):
                    findings.append(MonitorFinding(
                        "RISK_POLICY_HASH_MISSING", Severity.CRITICAL,
                        "Hash de politica ausente", "Assessment ASSESSED sem SHA-256 de politica valido.",
                        {"assessment_key": key}, f"RISK_POLICY_HASH_MISSING:{key}",
                    ))
            elif status == "BLOCKED":
                metrics["blocked_count"] += 1
                findings.append(MonitorFinding(
                    "RISK_POLICY_BLOCK", Severity.WARNING,
                    "Politica de risco bloqueou o sinal",
                    "O bloqueio e uma decisao de protecao, nao uma autorizacao de execucao.",
                    {"assessment_key": key, "violations": item.get("violations", [])},
                    f"RISK_POLICY_BLOCK:{key}",
                ))
            elif status == "PARTIAL":
                findings.append(MonitorFinding(
                    "RISK_ASSESSMENT_PARTIAL", Severity.WARNING,
                    "Avaliacao de risco parcial",
                    "A agregacao de risco contem estados divergentes; examine cada assessment individual.",
                    {"assessment_key": key}, f"RISK_ASSESSMENT_PARTIAL:{key}",
                ))
            elif status == "NOT_ASSESSED":
                metrics["not_assessed_count"] += 1
                findings.append(MonitorFinding(
                    "RISK_NOT_ASSESSED", Severity.CRITICAL,
                    "Risco nao avaliado", "Nao foi possivel concluir a avaliacao de risco; mantenha o sinal sem autorizacao.",
                    {"assessment_key": key, "reason_code": item.get("reason_code")},
                    f"RISK_NOT_ASSESSED:{key}",
                ))
            else:
                findings.append(MonitorFinding(
                    "RISK_STATUS_UNKNOWN", Severity.CRITICAL,
                    "Estado de risco desconhecido", f"Status inesperado: {status!r}.",
                    {"assessment_key": key}, f"RISK_STATUS_UNKNOWN:{key}",
                ))
            age = item.get("snapshot_age_seconds")
            if age is not None:
                try:
                    age_finite = (
                        not isinstance(age, bool) and isinstance(age, (int, float))
                        and math.isfinite(float(age)) and age >= 0
                    )
                except (OverflowError, TypeError, ValueError):
                    age_finite = False
                if not age_finite:
                    findings.append(MonitorFinding(
                        "RISK_SNAPSHOT_AGE_INVALID", Severity.CRITICAL,
                        "Idade do snapshot invalida", "snapshot_age_seconds esta malformado.",
                        {"assessment_key": key},
                    ))
                elif age > self.max_snapshot_age_seconds:
                    findings.append(MonitorFinding(
                        "RISK_SNAPSHOT_STALE", Severity.CRITICAL,
                        "Snapshot de risco vencido",
                        f"Snapshot com {age:.1f}s excede o limite de {self.max_snapshot_age_seconds:.1f}s.",
                        {"assessment_key": key, "age_seconds": age,
                         "max_age_seconds": self.max_snapshot_age_seconds},
                        f"RISK_SNAPSHOT_STALE:{key}",
                    ))
        status = _status(findings)
        return MonitorResult(component, status, checked.isoformat(),
                             f"{metrics['assessment_count']} assessment(s) avaliados; {len(findings)} finding(s).",
                             metrics, tuple(findings))


class ModelMonitor:
    """Detecta drift de features (PSI) e degradacao de previsoes.

    O monitor compara primeiro e segundo blocos cronologicos recebidos. O
    chamador deve fornecer previsoes fora da amostra, ordenadas no tempo.
    """

    def __init__(self, *, min_observations_per_window: int = 20,
                 max_mae_ratio: float = 1.5, min_accuracy_drop: float = 0.10,
                 psi_warning: float = 0.10, psi_critical: float = 0.25):
        if (isinstance(min_observations_per_window, bool)
                or not isinstance(min_observations_per_window, int)
                or min_observations_per_window < 2):
            raise ValueError("min_observations_per_window deve ser >= 2")
        for name, value in (("max_mae_ratio", max_mae_ratio),
                            ("min_accuracy_drop", min_accuracy_drop),
                            ("psi_warning", psi_warning),
                            ("psi_critical", psi_critical)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                raise ValueError(f"{name} deve ser positivo e finito")
            try:
                finite = math.isfinite(float(value))
            except (OverflowError, TypeError, ValueError):
                finite = False
            if not finite:
                raise ValueError(f"{name} deve ser positivo e finito")
        if max_mae_ratio <= 1:
            raise ValueError("max_mae_ratio deve ser maior que 1")
        if psi_warning >= psi_critical:
            raise ValueError("psi_warning deve ser menor que psi_critical")
        if min_accuracy_drop >= 1:
            raise ValueError("min_accuracy_drop deve ser menor que 1")
        self.min_observations_per_window = min_observations_per_window
        self.max_mae_ratio = float(max_mae_ratio)
        self.min_accuracy_drop = float(min_accuracy_drop)
        self.psi_warning = float(psi_warning)
        self.psi_critical = float(psi_critical)

    def evaluate_predictions(self, predicted_returns, realized_returns, *,
                             now: datetime | None = None,
                             component: str = "MODEL") -> MonitorResult:
        checked = _aware(now)
        findings: list[MonitorFinding] = []
        try:
            predictions = _finite_values(predicted_returns, name="predicted_returns")
            realized = _finite_values(realized_returns, name="realized_returns")
            if len(predictions) != len(realized):
                raise ValueError("previsoes e resultados devem ter o mesmo tamanho")
            size = self.min_observations_per_window
            if len(predictions) < size * 2:
                return MonitorResult(
                    component, MonitorStatus.UNKNOWN, checked.isoformat(),
                    f"Amostra insuficiente: sao necessarias {size * 2} observacoes.",
                    {"observation_count": len(predictions),
                     "minimum_required": size * 2}, (),
                )
        except ValueError as exc:
            return MonitorResult(
                component, MonitorStatus.CRITICAL, checked.isoformat(),
                "Entradas de previsao invalidas.", {},
                (MonitorFinding("MODEL_INPUT_INVALID", Severity.CRITICAL,
                                "Dados de modelo invalidos", str(exc)),),
            )
        split = len(predictions) // 2
        pred_base, pred_recent = predictions[:split], predictions[split:]
        real_base, real_recent = realized[:split], realized[split:]
        mae_base = mean(abs(p - r) for p, r in zip(pred_base, real_base))
        mae_recent = mean(abs(p - r) for p, r in zip(pred_recent, real_recent))
        ratio = (mae_recent / mae_base) if mae_base > 1e-15 else (1.0 if mae_recent <= 1e-15 else math.inf)
        accuracy_base = mean((p > 0) == (r > 0) for p, r in zip(pred_base, real_base))
        accuracy_recent = mean((p > 0) == (r > 0) for p, r in zip(pred_recent, real_recent))
        metrics = {
            "observation_count": len(predictions),
            "baseline_count": len(pred_base), "recent_count": len(pred_recent),
            "baseline_mae": mae_base, "recent_mae": mae_recent,
            "mae_ratio": ratio if math.isfinite(ratio) else None,
            "baseline_directional_accuracy": accuracy_base,
            "recent_directional_accuracy": accuracy_recent,
            "directional_accuracy_change": accuracy_recent - accuracy_base,
        }
        if ratio >= self.max_mae_ratio:
            findings.append(MonitorFinding(
                "MODEL_ERROR_DEGRADATION", Severity.CRITICAL,
                "Erro preditivo em degradacao",
                f"MAE recente e {ratio:.2f}x o MAE da janela de referencia.",
                {"baseline_mae": mae_base, "recent_mae": mae_recent,
                 "mae_ratio": ratio if math.isfinite(ratio) else "infinite"},
            ))
        elif ratio >= math.sqrt(self.max_mae_ratio):
            findings.append(MonitorFinding(
                "MODEL_ERROR_ELEVATED", Severity.WARNING,
                "Erro preditivo elevado", "O MAE recente esta acima da referencia.",
                {"baseline_mae": mae_base, "recent_mae": mae_recent,
                 "mae_ratio": ratio},
            ))
        accuracy_change = accuracy_recent - accuracy_base
        if accuracy_change <= -self.min_accuracy_drop:
            findings.append(MonitorFinding(
                "MODEL_DIRECTIONAL_DEGRADATION", Severity.WARNING,
                "Precisao direcional em queda",
                f"A precisao direcional caiu {abs(accuracy_change):.1%}.",
                {"baseline_accuracy": accuracy_base,
                 "recent_accuracy": accuracy_recent},
            ))
        status = _status(findings)
        return MonitorResult(component, status, checked.isoformat(),
                             f"Qualidade preditiva avaliada em {len(predictions)} pontos.",
                             metrics, tuple(findings))

    def evaluate_feature_drift(self, reference_values, current_values, *,
                               feature_name: str,
                               now: datetime | None = None,
                               component: str = "MODEL") -> MonitorResult:
        checked = _aware(now)
        try:
            reference = _finite_values(reference_values, name="reference_values", min_count=2)
            current = _finite_values(current_values, name="current_values", min_count=2)
            if not isinstance(feature_name, str) or not feature_name.strip():
                raise ValueError("feature_name obrigatorio")
            if (len(reference) < self.min_observations_per_window
                    or len(current) < self.min_observations_per_window):
                return MonitorResult(
                    component, MonitorStatus.UNKNOWN, checked.isoformat(),
                    "Amostra insuficiente para avaliar drift.",
                    {"feature": feature_name, "reference_count": len(reference),
                     "current_count": len(current),
                     "minimum_required": self.min_observations_per_window}, (),
                )
            psi = population_stability_index(reference, current)
        except ValueError as exc:
            return MonitorResult(
                component, MonitorStatus.CRITICAL, checked.isoformat(),
                "Avaliacao de drift invalida.", {},
                (MonitorFinding("MODEL_DRIFT_INPUT_INVALID", Severity.CRITICAL,
                                "Entrada de drift invalida", str(exc)),),
            )
        findings = []
        severity = (Severity.CRITICAL if psi >= self.psi_critical else
                    Severity.WARNING if psi >= self.psi_warning else None)
        if severity:
            findings.append(MonitorFinding(
                "MODEL_FEATURE_DRIFT", severity,
                "Mudanca de distribuicao detectada",
                f"PSI de {feature_name} = {psi:.4f}.",
                {"feature": feature_name, "psi": psi,
                 "warning_threshold": self.psi_warning,
                 "critical_threshold": self.psi_critical},
                f"MODEL_FEATURE_DRIFT:{feature_name}",
            ))
        status = _status(findings)
        return MonitorResult(component, status, checked.isoformat(),
                             f"Drift da feature {feature_name} avaliado.",
                             {"feature": feature_name, "psi": psi,
                              "reference_count": len(reference),
                              "current_count": len(current)}, tuple(findings))


def population_stability_index(reference, current, *, epsilon: float = 1e-6) -> float:
    """PSI com bins definidos apenas pela distribuicao de referencia."""
    base = _finite_values(reference, name="reference", min_count=2)
    sample = _finite_values(current, name="current", min_count=2)
    if isinstance(epsilon, bool) or not isinstance(epsilon, (int, float)) or not 0 < epsilon < 0.1:
        raise ValueError("epsilon deve estar entre 0 e 0.1")
    try:
        epsilon_finite = math.isfinite(float(epsilon))
    except (OverflowError, TypeError, ValueError):
        epsilon_finite = False
    if not epsilon_finite:
        raise ValueError("epsilon deve estar entre 0 e 0.1")
    ordered = sorted(base)
    quantile_points = []
    for index in range(1, 10):
        position = (len(ordered) - 1) * index / 10
        lower = int(math.floor(position))
        upper = int(math.ceil(position))
        fraction = position - lower
        quantile_points.append(ordered[lower] * (1 - fraction) + ordered[upper] * fraction)
    edges = sorted(set(quantile_points))
    bucket_count = len(edges) + 1
    base_counts = [0] * bucket_count
    current_counts = [0] * bucket_count
    for value in base:
        base_counts[bisect_left(edges, value)] += 1
    for value in sample:
        current_counts[bisect_left(edges, value)] += 1
    base_total = len(base)
    current_total = len(sample)
    psi = 0.0
    for left, right in zip(base_counts, current_counts):
        p = max(left / base_total, epsilon)
        q = max(right / current_total, epsilon)
        psi += (q - p) * math.log(q / p)
    return max(0.0, float(psi))


def _status(findings: list[MonitorFinding]) -> MonitorStatus:
    if any(item.severity == Severity.CRITICAL for item in findings):
        return MonitorStatus.CRITICAL
    if any(item.severity == Severity.WARNING for item in findings):
        return MonitorStatus.WARNING
    return MonitorStatus.OK
