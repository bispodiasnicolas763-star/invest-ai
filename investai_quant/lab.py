"""Laboratorio de estrategias: candidatos, experimentos reproduziveis e gates.

O laboratorio NAO envia ordens, nao fala com brokers e nao promove uma
estrategia a ativa. Avalia candidatos usando janelas walk-forward contiguas,
registra o dataset/config hashes e classifica resultados apenas como pesquisa
ou revisao humana. Comparar muitos candidatos no mesmo OOS continua sujeito
ao vies de selecao/multiplos testes; por isso nao existe auto-promocao.
"""

import itertools
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite
from numbers import Real

from investai_core.contracts import Bar
from investai_core.errors import ValidationError
from investai_core.ids import config_hash, new_id
from investai_core.storage import Database
from investai_quant.costs import CostModel
from investai_quant.backtest import Backtester
from investai_quant.strategies import (
    MovingAverageCross,
    RsiReversion,
    Strategy,
    VolatilityBreakout,
)
from investai_quant.walkforward import WFConfig, generate_windows, run_walkforward
from investai_quant.validation import (
    circular_block_bootstrap_mean_pvalue,
    holm_adjust,
)

_FACTORIES = {
    "ma_cross": MovingAverageCross,
    "rsi_reversion": RsiReversion,
    "vol_breakout": VolatilityBreakout,
}


@dataclass(frozen=True)
class StrategyCandidate:
    id: str
    name: str
    family: str
    parameters: dict
    config_hash: str
    created_at: str
    status: str


@dataclass(frozen=True)
class StrategyNestedExperiment:
    id: str
    config_hash: str
    dataset_hash: str
    protocol_hash: str
    status: str
    report: dict
    created_at: str
    execution: str = "DISABLED"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "config_hash": self.config_hash,
            "dataset_hash": self.dataset_hash,
            "protocol_hash": self.protocol_hash,
            "status": self.status,
            "report": dict(self.report),
            "created_at": self.created_at,
            "execution": self.execution,
            "promotion": "NOT_AUTOMATICALLY_ALLOWED",
        }


@dataclass(frozen=True)
class StrategyComparison:
    id: str
    config_hash: str
    dataset_hash: str
    protocol_hash: str
    status: str
    report: dict
    created_at: str
    execution: str = "DISABLED"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "config_hash": self.config_hash,
            "dataset_hash": self.dataset_hash,
            "protocol_hash": self.protocol_hash,
            "status": self.status,
            "report": dict(self.report),
            "created_at": self.created_at,
            "execution": self.execution,
            "promotion": "NOT_AUTOMATICALLY_ALLOWED",
        }


@dataclass(frozen=True)
class StrategyExperiment:
    id: str
    candidate_id: str
    symbol: str
    timeframe: str
    dataset_hash: str
    config_hash: str
    protocol_hash: str
    status: str
    metrics: dict
    walkforward: dict
    warnings: tuple
    execution: str = "DISABLED"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "candidate_id": self.candidate_id,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "dataset_hash": self.dataset_hash,
            "config_hash": self.config_hash,
            "protocol_hash": self.protocol_hash,
            "status": self.status,
            "metrics": dict(self.metrics),
            "walkforward": dict(self.walkforward),
            "warnings": list(self.warnings),
            "execution": self.execution,
            "promotion": "NOT_AUTOMATICALLY_ALLOWED",
        }


class StrategyLab:
    """Repositorio e avaliador de candidatos quantitativos."""

    def __init__(
        self,
        database: Database,
        *,
        minimum_windows: int = 3,
        minimum_positive_ratio: float = 0.5,
        minimum_average_oos_return: float = 0.0,
    ):
        if (isinstance(minimum_windows, bool) or not isinstance(minimum_windows, int)
                or minimum_windows < 1):
            raise ValueError("minimum_windows deve ser inteiro >= 1")
        for name, value in (
            ("minimum_positive_ratio", minimum_positive_ratio),
            ("minimum_average_oos_return", minimum_average_oos_return),
        ):
            if isinstance(value, bool) or not isinstance(value, Real):
                raise ValueError(f"{name} deve ser numerico")
            try:
                value = float(value)
            except (OverflowError, TypeError, ValueError):
                raise ValueError(f"{name} deve ser finito") from None
            if not isfinite(value):
                raise ValueError(f"{name} deve ser finito")
            if name == "minimum_positive_ratio" and not 0 <= value <= 1:
                raise ValueError("minimum_positive_ratio deve estar em [0,1]")
            if name == "minimum_average_oos_return":
                minimum_average_oos_return = value
        self.db = database
        self.minimum_windows = minimum_windows
        self.minimum_positive_ratio = float(minimum_positive_ratio)
        self.minimum_average_oos_return = float(minimum_average_oos_return)
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.connect() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS strategy_candidates ("
                "id TEXT PRIMARY KEY, name TEXT NOT NULL, family TEXT NOT NULL, "
                "parameters_json TEXT NOT NULL, config_hash TEXT NOT NULL UNIQUE, "
                "created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'RESEARCH_ONLY')"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS strategy_experiments ("
                "id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL, symbol TEXT NOT NULL, "
                "timeframe TEXT NOT NULL, dataset_hash TEXT NOT NULL, config_hash TEXT NOT NULL, "
                "protocol_hash TEXT NOT NULL, status TEXT NOT NULL, metrics_json TEXT NOT NULL, walkforward_json TEXT NOT NULL, "
                "warnings_json TEXT NOT NULL, created_at TEXT NOT NULL, "
                "FOREIGN KEY(candidate_id) REFERENCES strategy_candidates(id) ON DELETE RESTRICT, "
                "UNIQUE(candidate_id,symbol,timeframe,dataset_hash,config_hash))"
            )
            con.execute(
                "CREATE INDEX IF NOT EXISTS idx_strategy_runs_candidate "
                "ON strategy_experiments(candidate_id,created_at)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS strategy_comparisons ("
                "id TEXT PRIMARY KEY, config_hash TEXT NOT NULL UNIQUE, "
                "dataset_hash TEXT NOT NULL, protocol_hash TEXT NOT NULL, "
                "status TEXT NOT NULL, report_json TEXT NOT NULL, created_at TEXT NOT NULL)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS strategy_nested_experiments ("
                "id TEXT PRIMARY KEY, config_hash TEXT NOT NULL UNIQUE, "
                "dataset_hash TEXT NOT NULL, protocol_hash TEXT NOT NULL, "
                "status TEXT NOT NULL, report_json TEXT NOT NULL, created_at TEXT NOT NULL)"
            )

    @staticmethod
    def _build(family: str, parameters: dict) -> Strategy:
        if not isinstance(family, str) or family not in _FACTORIES:
            raise ValidationError(f"Familia nao suportada: {family!r}")
        if not isinstance(parameters, dict):
            raise ValidationError("parameters deve ser dicionario")
        if len(parameters) > 16:
            raise ValidationError("parameters excede 16 campos")
        try:
            json.dumps(parameters, sort_keys=True, allow_nan=False)
            strategy = _FACTORIES[family](**parameters)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"Parametros invalidos para {family}: {exc}") from exc
        if not isinstance(strategy, Strategy):
            raise ValidationError("Factory nao retornou Strategy")
        return strategy

    def register_candidate(self, name: str, family: str,
                           parameters: dict | None = None) -> StrategyCandidate:
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            raise ValidationError("name deve ser texto nao-vazio de ate 100 caracteres")
        parameters = {} if parameters is None else parameters
        # Instanciacao allowlist valida tipo, faixa e chaves; nenhuma classe
        # arbitraria ou import dinamico pode ser injetado no laboratorio.
        self._build(family, parameters)
        canonical_params = json.loads(json.dumps(parameters, sort_keys=True, allow_nan=False))
        digest = config_hash({"family": family, "parameters": canonical_params})
        now = datetime.now(timezone.utc).isoformat()
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            existing = con.execute(
                "SELECT * FROM strategy_candidates WHERE config_hash=?", (digest,)
            ).fetchone()
            if existing:
                return self._candidate_from_row(existing)
            candidate_id = new_id("strat")
            con.execute(
                "INSERT INTO strategy_candidates (id,name,family,parameters_json,config_hash,created_at,status) "
                "VALUES (?,?,?,?,?,?,?)",
                (candidate_id, name.strip(), family, json.dumps(canonical_params, sort_keys=True),
                 digest, now, "RESEARCH_ONLY"),
            )
            row = con.execute(
                "SELECT * FROM strategy_candidates WHERE id=?", (candidate_id,)
            ).fetchone()
        return self._candidate_from_row(row)

    @staticmethod
    def _candidate_from_row(row) -> StrategyCandidate:
        return StrategyCandidate(
            id=row["id"], name=row["name"], family=row["family"],
            parameters=json.loads(row["parameters_json"]),
            config_hash=row["config_hash"], created_at=row["created_at"],
            status=row["status"],
        )

    def candidate(self, candidate_id: str) -> StrategyCandidate | None:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT * FROM strategy_candidates WHERE id=?", (candidate_id,)
            ).fetchone()
        return self._candidate_from_row(row) if row else None

    def candidates(self) -> list:
        with self.db.connect() as con:
            rows = con.execute(
                "SELECT * FROM strategy_candidates ORDER BY created_at,id"
            ).fetchall()
        return [self._candidate_from_row(row) for row in rows]

    @staticmethod
    def _validate_dataset(bars: list) -> tuple[str, str, str]:
        if not isinstance(bars, (list, tuple)) or not bars:
            raise ValidationError("bars deve ser lista nao-vazia")
        if any(not isinstance(bar, Bar) for bar in bars):
            raise ValidationError("todos os elementos devem ser Bar")
        symbol = bars[0].symbol.strip().upper()
        timeframe = bars[0].timeframe
        asset_class = bars[0].asset_class
        previous = None
        payload = []
        for bar in bars:
            if (bar.symbol.strip().upper() != symbol or bar.timeframe != timeframe
                    or bar.asset_class != asset_class):
                raise ValidationError("dataset deve conter um unico simbolo/timeframe")
            timestamp = bar.open_time.astimezone(timezone.utc).isoformat()
            if previous is not None and timestamp <= previous:
                raise ValidationError("bars devem estar estritamente ordenadas sem duplicatas")
            previous = timestamp
            payload.append({
                "t": timestamp, "o": bar.open, "h": bar.high,
                "l": bar.low, "c": bar.close, "v": bar.volume,
                "asset_class": bar.asset_class, "adjusted": bar.adjusted,
            })
        return symbol, timeframe, config_hash(payload)

    def evaluate(
        self,
        candidate_id: str,
        bars: list,
        wf_config: WFConfig,
        *,
        cost_model: CostModel | None = None,
        initial_cash: float = 10_000.0,
    ) -> StrategyExperiment:
        candidate = self.candidate(candidate_id)
        if candidate is None:
            raise ValidationError(f"Candidato inexistente: {candidate_id}")
        if not isinstance(wf_config, WFConfig):
            raise ValidationError("wf_config deve ser WFConfig")
        symbol, timeframe, dataset_hash = self._validate_dataset(bars)
        strategy = self._build(candidate.family, candidate.parameters)
        costs = cost_model or CostModel()
        if not isinstance(costs, CostModel):
            raise ValidationError("cost_model deve ser CostModel")
        if isinstance(initial_cash, bool) or not isinstance(initial_cash, Real):
            raise ValidationError("initial_cash deve ser numerico")
        try:
            initial_cash = float(initial_cash)
        except (OverflowError, TypeError, ValueError):
            raise ValidationError("initial_cash deve ser finito e positivo") from None
        if not isfinite(initial_cash) or initial_cash <= 0:
            raise ValidationError("initial_cash deve ser finito e positivo")

        wf = run_walkforward(
            strategy, list(bars), wf_config, symbol=symbol,
            timeframe=timeframe, cost_model=costs, initial_cash=initial_cash,
        )
        test_returns = wf.test_returns()
        window_count = len(test_returns)
        positive_count = sum(1 for value in test_returns if value > 0)
        positive_ratio = positive_count / window_count if window_count else 0.0
        average_oos = sum(test_returns) / window_count if window_count else 0.0
        worst_oos = min(test_returns) if test_returns else 0.0
        metrics = {
            "window_count": window_count,
            "positive_windows": positive_count,
            "positive_window_ratio": round(positive_ratio, 8),
            "average_oos_return_percent": round(average_oos, 8),
            "worst_oos_return_percent": round(worst_oos, 8),
            "minimum_windows_required": self.minimum_windows,
            "minimum_positive_ratio_required": self.minimum_positive_ratio,
            "minimum_average_oos_return_required": self.minimum_average_oos_return,
        }
        if window_count < self.minimum_windows:
            status = "INSUFFICIENT_EVIDENCE"
        elif (positive_ratio < self.minimum_positive_ratio
              or average_oos <= self.minimum_average_oos_return
              or wf.warnings):
            status = "REJECTED_BY_HEURISTIC"
        else:
            status = "REVIEW_REQUIRED"

        protocol_config = {
            "wf": {
                "train_bars": wf_config.train_bars,
                "test_bars": wf_config.test_bars,
                "step_bars": wf_config.step_bars,
                "stop_percent": wf_config.stop_percent,
                "purge_bars": wf_config.purge_bars,
                "embargo_bars": wf_config.embargo_bars,
            },
            "costs": costs.to_dict(),
            "initial_cash": initial_cash,
            "minimum_windows": self.minimum_windows,
            "minimum_positive_ratio": self.minimum_positive_ratio,
            "minimum_average_oos_return": self.minimum_average_oos_return,
        }
        protocol_hash = config_hash(protocol_config)
        run_hash = config_hash({
            "candidate_hash": candidate.config_hash,
            "protocol_hash": protocol_hash,
        })
        now = datetime.now(timezone.utc).isoformat()
        report = wf.to_dict()
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            existing = con.execute(
                "SELECT * FROM strategy_experiments WHERE candidate_id=? AND symbol=? "
                "AND timeframe=? AND dataset_hash=? AND config_hash=?",
                (candidate_id, symbol, timeframe, dataset_hash, run_hash),
            ).fetchone()
            if existing:
                return self._experiment_from_row(existing)
            experiment_id = new_id("exp")
            con.execute(
                "INSERT INTO strategy_experiments (id,candidate_id,symbol,timeframe,dataset_hash,"
                "config_hash,protocol_hash,status,metrics_json,walkforward_json,warnings_json,created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (experiment_id, candidate_id, symbol, timeframe, dataset_hash, run_hash,
                 protocol_hash, status, json.dumps(metrics, sort_keys=True), json.dumps(report, sort_keys=True),
                 json.dumps(wf.warnings, ensure_ascii=False), now),
            )
            row = con.execute(
                "SELECT * FROM strategy_experiments WHERE id=?", (experiment_id,)
            ).fetchone()
        return self._experiment_from_row(row)

    def evaluate_nested(
        self,
        candidate_ids,
        bars: list,
        outer_config: WFConfig,
        inner_config: WFConfig,
        *,
        cost_model: CostModel | None = None,
        initial_cash: float = 10_000.0,
        minimum_inner_windows: int = 2,
    ) -> StrategyNestedExperiment:
        """Nested walk-forward cronologico: selecao interna, teste externo.

        A lista de candidatos deve ser definida antes da avaliacao. Para cada
        fold externo, candidatos sao ordenados exclusivamente pelo OOS interno
        calculado no segmento externo de treino. O escolhido e testado uma vez
        no segmento externo intocado. O metodo nao atualiza status/promove.
        """
        if isinstance(candidate_ids, (str, bytes)) or not isinstance(candidate_ids, (list, tuple)):
            raise ValidationError("candidate_ids deve ser lista/tupla")
        ids = list(candidate_ids)
        if not 2 <= len(ids) <= 128:
            raise ValidationError("nested evaluation requer de 2 a 128 candidatos")
        if any(not isinstance(item, str) or not item.strip() for item in ids):
            raise ValidationError("candidate_id invalido")
        if len(set(ids)) != len(ids):
            raise ValidationError("candidate_ids duplicados")
        if not isinstance(outer_config, WFConfig) or not isinstance(inner_config, WFConfig):
            raise ValidationError("outer_config e inner_config devem ser WFConfig")
        if isinstance(minimum_inner_windows, bool) or not isinstance(minimum_inner_windows, int) or minimum_inner_windows < 2:
            raise ValidationError("minimum_inner_windows deve ser inteiro >= 2")
        symbol, timeframe, dataset_hash = self._validate_dataset(bars)
        candidate_records = [self.candidate(item) for item in ids]
        if any(item is None for item in candidate_records):
            missing = [candidate_id for candidate_id, item in zip(ids, candidate_records) if item is None]
            raise ValidationError(f"candidatos inexistentes: {missing}")
        costs = cost_model or CostModel()
        if not isinstance(costs, CostModel):
            raise ValidationError("cost_model deve ser CostModel")
        if isinstance(initial_cash, bool) or not isinstance(initial_cash, Real):
            raise ValidationError("initial_cash deve ser numerico")
        initial_cash = float(initial_cash)
        if not isfinite(initial_cash) or initial_cash <= 0:
            raise ValidationError("initial_cash deve ser finito e positivo")

        outer_specs = generate_windows(len(bars), outer_config)
        outer_backtester = Backtester(cost_model=costs, initial_cash=initial_cash)
        folds = []
        for spec in outer_specs:
            inner_train = list(bars[spec["train_start"]:spec["train_end"]])
            outer_test = list(bars[spec["test_start"]:spec["test_end"]])
            ranked = []
            for candidate in candidate_records:
                strategy = self._build(candidate.family, candidate.parameters)
                try:
                    inner_report = run_walkforward(
                        strategy, inner_train, inner_config,
                        symbol=symbol, timeframe=timeframe,
                        cost_model=costs, initial_cash=initial_cash,
                    )
                except ValueError:
                    continue
                inner_returns = inner_report.test_returns()
                if len(inner_returns) < minimum_inner_windows:
                    continue
                average = sum(inner_returns) / len(inner_returns)
                positive_ratio = sum(value > 0 for value in inner_returns) / len(inner_returns)
                ranked.append({
                    "candidate_id": candidate.id,
                    "candidate_hash": candidate.config_hash,
                    "inner_window_count": len(inner_returns),
                    "inner_average_oos_return_percent": round(average, 8),
                    "inner_positive_window_ratio": round(positive_ratio, 8),
                    "inner_warnings": list(inner_report.warnings),
                })
            ranked.sort(key=lambda item: (
                -item["inner_average_oos_return_percent"],
                -item["inner_positive_window_ratio"],
                item["candidate_id"],
            ))
            selected = ranked[0] if ranked else None
            outer_result = None
            if selected is not None:
                selected_candidate = next(
                    item for item in candidate_records if item.id == selected["candidate_id"]
                )
                selected_strategy = self._build(
                    selected_candidate.family, selected_candidate.parameters
                )
                backtest = outer_backtester.run(
                    selected_strategy, outer_test, symbol=symbol,
                    timeframe=timeframe, stop_percent=outer_config.stop_percent,
                )
                outer_result = backtest.metrics
            folds.append({
                "fold": spec["index"],
                "outer_train": [spec["train_start"], spec["train_end"]],
                "outer_purged_bars": spec["purged_bars"],
                "outer_embargo_bars": spec["embargo_bars"],
                "outer_test": [spec["test_start"], spec["test_end"]],
                "selected_candidate_id": selected["candidate_id"] if selected else None,
                "inner_candidates": ranked,
                "outer_oos_metrics": outer_result,
            })

        outer_returns = [
            item["outer_oos_metrics"].get("total_return_percent", 0.0)
            for item in folds if item["outer_oos_metrics"] is not None
        ]
        complete = len(outer_returns) == len(outer_specs)
        report = {
            "symbol": symbol,
            "timeframe": timeframe,
            "candidate_ids": sorted(ids),
            "outer_fold_count": len(outer_specs),
            "completed_outer_folds": len(outer_returns),
            "outer_average_oos_return_percent": (
                round(sum(outer_returns) / len(outer_returns), 8) if outer_returns else None
            ),
            "outer_positive_fold_ratio": (
                round(sum(value > 0 for value in outer_returns) / len(outer_returns), 8)
                if outer_returns else None
            ),
            "outer_returns_percent": [round(value, 8) for value in outer_returns],
            "folds": folds,
            "selection_rule": "MAXIMUM_INNER_AVERAGE_OOS_RETURN; TIE_BREAK_POSITIVE_RATIO_THEN_CANDIDATE_ID",
            "outer_test_used_for_selection": False,
            "automatic_winner": None,
            "limitations": [
                "A lista de candidatos precisa ser pre-registrada e imutavel durante o experimento.",
                "O resultado e condicionado ao dataset, custos, candidatos e protocolo declarados.",
                "Nao substitui SPA/Reality Check nem validacao em outro periodo/mercado.",
            ],
        }
        protocol = {
            "candidate_ids": sorted(ids),
            "outer": {
                "train_bars": outer_config.train_bars,
                "test_bars": outer_config.test_bars,
                "purge_bars": outer_config.purge_bars,
                "embargo_bars": outer_config.embargo_bars,
                "stop_percent": outer_config.stop_percent,
            },
            "inner": {
                "train_bars": inner_config.train_bars,
                "test_bars": inner_config.test_bars,
                "purge_bars": inner_config.purge_bars,
                "embargo_bars": inner_config.embargo_bars,
                "stop_percent": inner_config.stop_percent,
            },
            "costs": costs.to_dict(),
            "initial_cash": initial_cash,
            "minimum_inner_windows": minimum_inner_windows,
        }
        protocol_hash = config_hash(protocol)
        nested_hash = config_hash({"dataset_hash": dataset_hash, "protocol_hash": protocol_hash})
        status = "NESTED_OOS_COMPLETE" if complete else "INSUFFICIENT_INNER_EVIDENCE"
        created_at = datetime.now(timezone.utc).isoformat()
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            existing = con.execute(
                "SELECT * FROM strategy_nested_experiments WHERE config_hash=?",
                (nested_hash,),
            ).fetchone()
            if existing:
                return self._nested_from_row(existing)
            nested_id = new_id("nest")
            con.execute(
                "INSERT INTO strategy_nested_experiments "
                "(id,config_hash,dataset_hash,protocol_hash,status,report_json,created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (nested_id, nested_hash, dataset_hash, protocol_hash, status,
                 json.dumps(report, sort_keys=True), created_at),
            )
            row = con.execute(
                "SELECT * FROM strategy_nested_experiments WHERE id=?", (nested_id,)
            ).fetchone()
        return self._nested_from_row(row)

    @staticmethod
    def _nested_from_row(row) -> StrategyNestedExperiment:
        return StrategyNestedExperiment(
            id=row["id"], config_hash=row["config_hash"],
            dataset_hash=row["dataset_hash"], protocol_hash=row["protocol_hash"],
            status=row["status"], report=json.loads(row["report_json"]),
            created_at=row["created_at"],
        )

    def nested_experiment(self, nested_id: str) -> StrategyNestedExperiment | None:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT * FROM strategy_nested_experiments WHERE id=?", (nested_id,)
            ).fetchone()
        return self._nested_from_row(row) if row else None

    def compare_experiments(
        self,
        experiment_ids,
        *,
        alpha: float = 0.05,
        resamples: int = 2000,
        block_size: int = 2,
        seed: int = 42,
        minimum_windows: int = 8,
    ) -> StrategyComparison:
        """Compara candidatos no mesmo OOS com bootstrap em blocos + Holm.

        O teste e exploratorio: exige coorte identica (dataset, simbolo,
        timeframe e protocolo), corrige o erro familiar e nunca promove
        estrategias. Amostras curtas recebem status de evidencia insuficiente.
        """
        if isinstance(experiment_ids, (str, bytes)) or not isinstance(experiment_ids, (list, tuple)):
            raise ValidationError("experiment_ids deve ser lista/tupla")
        ids = [item for item in experiment_ids]
        if len(ids) < 2 or len(ids) > 256:
            raise ValidationError("compare requer de 2 a 256 experimentos")
        if any(not isinstance(item, str) or not item.strip() for item in ids):
            raise ValidationError("experiment_id invalido")
        if len(set(ids)) != len(ids):
            raise ValidationError("experiment_ids duplicados")
        if isinstance(alpha, bool) or not isinstance(alpha, Real):
            raise ValidationError("alpha deve ser numerico")
        alpha = float(alpha)
        if not isfinite(alpha) or not 0 < alpha < 0.5:
            raise ValidationError("alpha deve estar em (0, 0.5)")
        if isinstance(minimum_windows, bool) or not isinstance(minimum_windows, int) or minimum_windows < 8:
            raise ValidationError("minimum_windows deve ser inteiro >= 8")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ValidationError("seed deve ser inteiro")

        experiments = []
        for experiment_id in ids:
            item = self.experiment(experiment_id)
            if item is None:
                raise ValidationError(f"Experimento inexistente: {experiment_id}")
            experiments.append(item)
        experiments.sort(key=lambda item: item.id)
        cohort = {
            (item.dataset_hash, item.protocol_hash, item.symbol, item.timeframe)
            for item in experiments
        }
        if len(cohort) != 1:
            raise ValidationError(
                "experimentos devem compartilhar dataset, protocolo, simbolo e timeframe"
            )
        dataset_hash, protocol_hash, symbol, timeframe = next(iter(cohort))

        return_series = {}
        window_counts = {}
        for item in experiments:
            raw = item.walkforward.get("test_returns")
            if not isinstance(raw, list) or len(raw) < 2:
                raise ValidationError(
                    f"Experimento {item.id} nao possui janelas OOS suficientes"
                )
            values = []
            for index, value in enumerate(raw):
                if isinstance(value, bool) or not isinstance(value, Real):
                    raise ValidationError(f"retorno OOS invalido em {item.id}[{index}]")
                number = float(value)
                if not isfinite(number):
                    raise ValidationError(f"retorno OOS nao-finito em {item.id}[{index}]")
                values.append(number)
            return_series[item.id] = values
            window_counts[item.id] = len(values)
        if len({len(values) for values in return_series.values()}) != 1:
            raise ValidationError("experimentos precisam ter as mesmas janelas OOS")
        if isinstance(block_size, bool) or not isinstance(block_size, int) or block_size < 1:
            raise ValidationError("block_size deve ser inteiro positivo")
        if block_size > min(window_counts.values()):
            raise ValidationError("block_size excede o numero de janelas")

        raw_pvalues = {}
        means = {}
        for offset, item in enumerate(experiments):
            values = return_series[item.id]
            means[item.id] = sum(values) / len(values)
            raw_pvalues[item.id] = circular_block_bootstrap_mean_pvalue(
                values, resamples=resamples, block_size=block_size,
                seed=seed + offset,
            )
        adjusted = holm_adjust(raw_pvalues)
        enough_data = min(window_counts.values()) >= minimum_windows
        details = []
        for item in experiments:
            mean_return = means[item.id]
            adjusted_p = adjusted[item.id]
            details.append({
                "experiment_id": item.id,
                "candidate_id": item.candidate_id,
                "mean_oos_return_percent": round(mean_return, 8),
                "window_count": window_counts[item.id],
                "raw_block_bootstrap_pvalue": round(raw_pvalues[item.id], 8),
                "holm_adjusted_pvalue": round(adjusted_p, 8),
                "positive_after_familywise_correction": bool(
                    enough_data and mean_return > 0 and adjusted_p <= alpha
                ),
            })
        status = "EXPLORATORY_REVIEW" if enough_data else "INSUFFICIENT_EVIDENCE"
        protocol = {
            "experiment_ids": sorted(ids),
            "dataset_hash": dataset_hash,
            "protocol_hash": protocol_hash,
            "symbol": symbol,
            "timeframe": timeframe,
            "alpha": alpha,
            "resamples": resamples,
            "block_size": block_size,
            "seed": seed,
            "minimum_windows": minimum_windows,
        }
        comparison_hash = config_hash(protocol)
        created_at = datetime.now(timezone.utc).isoformat()
        report = {
            "symbol": symbol,
            "timeframe": timeframe,
            "experiment_count": len(experiments),
            "minimum_windows_required": minimum_windows,
            "evidence_sufficient": enough_data,
            "alpha": alpha,
            "method": "CIRCULAR_BLOCK_BOOTSTRAP_MEAN_TEST_PLUS_HOLM",
            "method_limitations": [
                "Inferencia exploratoria, sensivel a amostra e escolha do block_size.",
                "Nao substitui nested CV, SPA/Reality Check ou revisao de data snooping.",
                "Resultados nao autorizam promocao nem execucao.",
            ],
            "results": details,
            "automatic_winner": None,
        }
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            existing = con.execute(
                "SELECT * FROM strategy_comparisons WHERE config_hash=?",
                (comparison_hash,),
            ).fetchone()
            if existing:
                return self._comparison_from_row(existing)
            comparison_id = new_id("cmp")
            con.execute(
                "INSERT INTO strategy_comparisons "
                "(id,config_hash,dataset_hash,protocol_hash,status,report_json,created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (comparison_id, comparison_hash, dataset_hash, protocol_hash,
                 status, json.dumps(report, sort_keys=True), created_at),
            )
            row = con.execute(
                "SELECT * FROM strategy_comparisons WHERE id=?", (comparison_id,)
            ).fetchone()
        return self._comparison_from_row(row)

    @staticmethod
    def _comparison_from_row(row) -> StrategyComparison:
        return StrategyComparison(
            id=row["id"], config_hash=row["config_hash"],
            dataset_hash=row["dataset_hash"], protocol_hash=row["protocol_hash"],
            status=row["status"], report=json.loads(row["report_json"]),
            created_at=row["created_at"],
        )

    def comparison(self, comparison_id: str) -> StrategyComparison | None:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT * FROM strategy_comparisons WHERE id=?", (comparison_id,)
            ).fetchone()
        return self._comparison_from_row(row) if row else None

    @staticmethod
    def _experiment_from_row(row) -> StrategyExperiment:
        return StrategyExperiment(
            id=row["id"], candidate_id=row["candidate_id"], symbol=row["symbol"],
            timeframe=row["timeframe"], dataset_hash=row["dataset_hash"],
            config_hash=row["config_hash"], protocol_hash=row["protocol_hash"], status=row["status"],
            metrics=json.loads(row["metrics_json"]),
            walkforward=json.loads(row["walkforward_json"]),
            warnings=tuple(json.loads(row["warnings_json"])),
        )

    def experiment(self, experiment_id: str) -> StrategyExperiment | None:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT * FROM strategy_experiments WHERE id=?", (experiment_id,)
            ).fetchone()
        return self._experiment_from_row(row) if row else None

    def experiments(self, candidate_id: str | None = None) -> list:
        sql = "SELECT * FROM strategy_experiments"
        params: tuple = ()
        if candidate_id is not None:
            sql += " WHERE candidate_id=?"
            params = (candidate_id,)
        sql += " ORDER BY rowid"
        with self.db.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._experiment_from_row(row) for row in rows]

    def generate_grid(self, family: str, parameter_grid: dict, *,
                      name_prefix: str | None = None, max_candidates: int = 128) -> list:
        """Registra grade cartesiana limitada; nao escolhe vencedor automaticamente."""
        if not isinstance(family, str) or family not in _FACTORIES:
            raise ValidationError(f"Familia nao suportada: {family!r}")
        if not isinstance(parameter_grid, dict) or not parameter_grid:
            raise ValidationError("parameter_grid deve ser dicionario nao-vazio")
        if name_prefix is not None and (not isinstance(name_prefix, str) or not name_prefix.strip()):
            raise ValidationError("name_prefix deve ser texto nao-vazio ou None")
        if (isinstance(max_candidates, bool) or not isinstance(max_candidates, int)
                or not 1 <= max_candidates <= 1000):
            raise ValidationError("max_candidates deve estar entre 1 e 1000")
        keys = sorted(parameter_grid)
        values = []
        combinations = 1
        for key in keys:
            choices = parameter_grid[key]
            if not isinstance(choices, (list, tuple)) or not choices:
                raise ValidationError(f"grade de {key} deve ser lista nao-vazia")
            combinations *= len(choices)
            if combinations > max_candidates:
                raise ValidationError(
                    f"grade produz {combinations} candidatos; limite={max_candidates}"
                )
            values.append(choices)
        candidates = []
        for index, choice in enumerate(itertools.product(*values), start=1):
            parameters = dict(zip(keys, choice))
            label = f"{name_prefix or family}_{index:03d}"
            candidates.append(self.register_candidate(label, family, parameters))
        return candidates

    def compare(self, experiment_ids: list) -> list:
        """Compara experiencias apenas quando dataset/timeframe/simbolo coincidem."""
        if not isinstance(experiment_ids, list) or not experiment_ids:
            raise ValidationError("experiment_ids deve ser lista nao-vazia")
        if any(not isinstance(item, str) or not item.strip() for item in experiment_ids):
            raise ValidationError("cada experiment_id deve ser texto nao-vazio")
        if len(set(experiment_ids)) != len(experiment_ids):
            raise ValidationError("experiment_ids duplicados")
        found = [self.experiment(item) for item in experiment_ids]
        if any(item is None for item in found):
            raise ValidationError("uma ou mais experiencias nao existem")
        identity = {(item.symbol, item.timeframe, item.dataset_hash, item.protocol_hash)
                    for item in found}
        if len(identity) != 1:
            raise ValidationError(
                "comparacao exige mesmo simbolo, timeframe, dataset, custos e protocolo walk-forward"
            )
        return sorted(
            found,
            key=lambda item: (
                item.metrics["average_oos_return_percent"],
                item.metrics["positive_window_ratio"],
            ),
            reverse=True,
        )
