"""Walk-forward analysis com anti-leakage.

Garantias:
1. Em cada janela, o teste e CONTIGUO e POSTERIOR ao treino.
2. As janelas out-of-sample nao se sobrepoem nem deixam lacunas.
3. Dados OOS de uma janela anterior podem integrar o treino da seguinte
   apenas depois de aquele periodo ter ocorrido cronologicamente.
3. As metricas do teste NAO retroalimentam a escolha de parametros
   dentro do mesmo relatorio (o relatorio apenas reporta).
4. Hash de configuracao por janela (reprodutibilidade, I7).
"""

from dataclasses import dataclass, field
from datetime import datetime

from investai_core.ids import config_hash
from investai_quant.backtest import Backtester, CostModel
from investai_quant.strategies import Strategy


@dataclass(frozen=True)
class WFConfig:
    """Dimensoes do walk-forward em numero de barras."""

    train_bars: int
    test_bars: int
    step_bars: int | None = None  # padrao: igual a test_bars
    stop_percent: float | None = None
    purge_bars: int = 0
    embargo_bars: int = 0

    def __post_init__(self):
        for name, value, minimum in (
            ("train_bars", self.train_bars, 2),
            ("test_bars", self.test_bars, 1),
        ):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} deve ser inteiro")
            if value < minimum:
                raise ValueError(f"{name} deve ser >= {minimum}")
        if self.step_bars is not None and (
            isinstance(self.step_bars, bool)
            or not isinstance(self.step_bars, int)
            or self.step_bars < 1
        ):
            raise ValueError("step_bars deve ser inteiro >= 1")
        step = self.step_bars or self.test_bars
        if step != self.test_bars:
            raise ValueError(
                "step_bars deve ser igual a test_bars para garantir "
                "janelas OOS sem sobreposicao nem lacunas"
            )
        for name, value in (("purge_bars", self.purge_bars),
                            ("embargo_bars", self.embargo_bars)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} deve ser inteiro >= 0")
        if self.purge_bars > self.train_bars - 2:
            raise ValueError("purge_bars deve preservar ao menos duas barras de treino")
        if self.stop_percent is not None:
            if (isinstance(self.stop_percent, bool)
                    or not isinstance(self.stop_percent, (int, float))):
                raise ValueError("stop_percent deve ser numerico")
            try:
                finite_stop = float(self.stop_percent)
            except (OverflowError, TypeError, ValueError):
                raise ValueError("stop_percent deve ser finito") from None
            if not 0 < finite_stop < 100:
                raise ValueError("stop_percent deve estar entre 0 e 100")


@dataclass(frozen=True)
class Window:
    """Uma janela treino->teste (indices semi-abertos [i, f))."""

    index: int
    train_start: int
    train_end: int
    test_start: int
    test_end: int
    train_metrics: dict
    test_metrics: dict
    config_hash: str
    purged_bars: int = 0
    embargo_bars: int = 0

    @property
    def is_contiguous(self) -> bool:
        """True somente quando nenhum intervalo foi purgado/embargado."""
        return self.train_end == self.test_start


@dataclass
class WalkForwardReport:
    """Relatorio agregado de todas as janelas."""

    strategy: str
    symbol: str
    timeframe: str
    windows: list
    warnings: list = field(default_factory=list)
    config_hash: str = ""

    @property
    def window_count(self) -> int:
        return len(self.windows)

    @property
    def all_contiguous(self) -> bool:
        return all(w.is_contiguous for w in self.windows)

    def train_returns(self) -> list:
        return [w.train_metrics.get("total_return_percent", 0.0)
                for w in self.windows]

    def test_returns(self) -> list:
        return [w.test_metrics.get("total_return_percent", 0.0)
                for w in self.windows]

    def to_dict(self) -> dict:
        return {
            "strategy": self.strategy,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "window_count": self.window_count,
            "all_contiguous": self.all_contiguous,
            "train_returns": self.train_returns(),
            "test_returns": self.test_returns(),
            "warnings": list(self.warnings),
            "config_hash": self.config_hash,
            "windows": [
                {
                    "index": w.index,
                    "train": [w.train_start, w.train_end],
                    "test": [w.test_start, w.test_end],
                    "train_metrics": w.train_metrics,
                    "test_metrics": w.test_metrics,
                    "config_hash": w.config_hash,
                    "purged_bars": w.purged_bars,
                    "embargo_bars": w.embargo_bars,
                }
                for w in self.windows
            ],
        }


def generate_windows(n_bars: int, config: WFConfig) -> list:
    """Gera janelas [treino][teste] contiguas e nao-sobrepostas."""
    if isinstance(n_bars, bool) or not isinstance(n_bars, int) or n_bars < 0:
        raise ValueError("n_bars deve ser inteiro >= 0")
    step = config.step_bars or config.test_bars
    windows = []
    index = 0
    train_start = 0
    while True:
        nominal_train_end = train_start + config.train_bars
        train_end = nominal_train_end - config.purge_bars
        test_start = nominal_train_end + config.embargo_bars
        test_end = test_start + config.test_bars
        if test_end > n_bars:
            break
        windows.append({
            "index": index,
            "train_start": train_start,
            "train_end": train_end,
            "nominal_train_end": nominal_train_end,
            "purge_start": train_end,
            "purge_end": nominal_train_end,
            "test_start": test_start,
            "test_end": test_end,
            "purged_bars": config.purge_bars,
            "embargo_bars": config.embargo_bars,
        })
        index += 1
        train_start += step
    if not windows:
        raise ValueError(
            f"Serie com {n_bars} barras insuficiente para "
            f"train={config.train_bars} + test={config.test_bars}"
        )
    return windows


def run_walkforward(
    strategy: Strategy,
    bars: list,
    config: WFConfig,
    *,
    symbol: str = "SYMBOL",
    timeframe: str = "1h",
    cost_model: CostModel | None = None,
    initial_cash: float = 10_000.0,
) -> WalkForwardReport:
    """Executa backtest treino e teste em cada janela.

    Estrategia REUTILIZADA entre janelas (deve ser stateless — todas as
    estrategias da biblioteca sao). Janelas OOS sao contiguas e nao
    sobrepostas; periodos OOS anteriores podem virar historico no treino
    da janela seguinte, como ocorre em operacao cronologica. Metricas de teste sao apenas
    reportadas; nada e otimizado com elas aqui.
    """
    specs = generate_windows(len(bars), config)
    backtester = Backtester(cost_model=cost_model,
                            initial_cash=initial_cash)
    windows: list = []

    for spec in specs:
        train_slice = bars[spec["train_start"]: spec["train_end"]]
        test_slice = bars[spec["test_start"]: spec["test_end"]]

        train_report = backtester.run(
            strategy, train_slice, symbol=symbol, timeframe=timeframe,
            stop_percent=config.stop_percent,
        )
        test_report = backtester.run(
            strategy, test_slice, symbol=symbol, timeframe=timeframe,
            stop_percent=config.stop_percent,
        )

        window = Window(
            index=spec["index"],
            train_start=spec["train_start"],
            train_end=spec["train_end"],
            test_start=spec["test_start"],
            test_end=spec["test_end"],
            train_metrics=train_report.metrics,
            test_metrics=test_report.metrics,
            config_hash=config_hash(
                {
                    "train": [spec["train_start"], spec["train_end"]],
                    "test": [spec["test_start"], spec["test_end"]],
                    "train_hash": train_report.config_hash,
                    "test_hash": test_report.config_hash,
                    "purged_bars": config.purge_bars,
                    "embargo_bars": config.embargo_bars,
                }
            ),
            purged_bars=config.purge_bars,
            embargo_bars=config.embargo_bars,
        )
        windows.append(window)

    report = WalkForwardReport(
        strategy=strategy.name,
        symbol=symbol,
        timeframe=timeframe,
        windows=windows,
        config_hash=config_hash(
            {
                "train_bars": config.train_bars,
                "test_bars": config.test_bars,
                "step_bars": config.step_bars,
                "stop_percent": config.stop_percent,
                "purge_bars": config.purge_bars,
                "embargo_bars": config.embargo_bars,
                "costs": (cost_model or CostModel()).to_dict(),
                "initial_cash": initial_cash,
                "strategy": strategy.name,
            }
        ),
    )
    report.warnings = detect_overfitting(report)
    return report


def detect_overfitting(report: WalkForwardReport) -> list:
    """Sinais de overfitting estatistico (heuristica declarada).

    Regras (documentadas, sem ambiguidade):
    - W1: retorno medio de TREINO > 0 e medio de TESTE < 0.
    - W2: treino medio > 0 e teste medio < 50% do treino medio.
    - W3: metade (ou menos) das janelas com teste positivo.
    """
    warnings = []
    train = report.train_returns()
    test = report.test_returns()
    if not train or not test:
        return warnings

    avg_train = sum(train) / len(train)
    avg_test = sum(test) / len(test)

    if avg_train > 0 and avg_test < 0:
        warnings.append(
            "W1: treino positivo e teste negativo (possivel overfitting)"
        )
    if avg_train > 0 and avg_test < 0.5 * avg_train:
        warnings.append(
            "W2: degradacao superior a 50% do treino no teste"
        )
    positives = sum(1 for value in test if value > 0)
    if positives <= len(test) / 2:
        warnings.append(
            f"W3: apenas {positives}/{len(test)} janelas positivas no teste"
        )
    return warnings
