"""Backtester deterministico para posicoes LONG e SHORT.

Ordem conservadora por barra (sem look-ahead):
1. Stop intrabar e verificado contra low (LONG) ou high (SHORT); gaps
   executam na abertura, em preco pior para a posicao.
2. Sinal calculado com dados ate a barra atual.
3. Execucao do sinal no fechamento com slippage e taxa.
4. Equity marcada a mercado no fechamento.

Um sinal oposto fecha a posicao atual; nao abre a posicao inversa na
mesma barra. A proxima barra/sinal pode abrir a nova direcao. SHORT usa
margem 1:1 (notional reservado); nao modela funding, borrow fee ou
liquidacao de exchange. Nunca autoriza operacoes reais.
"""

from dataclasses import dataclass, field
from datetime import datetime
from math import isfinite
from numbers import Real

from investai_core.contracts import Bar
from investai_core.ids import config_hash
from investai_quant.costs import CostModel
from investai_quant.metrics import compute_metrics
from investai_quant.strategies import Signal, Strategy


@dataclass(frozen=True)
class Trade:
    """Trade fechado do backtest."""

    entry_time: datetime
    exit_time: datetime
    side: str
    entry_price: float
    exit_price: float
    quantity: float
    fees: float
    net_pnl: float
    exit_reason: str  # SIGNAL | STOP | END

    def to_dict(self) -> dict:
        return {
            "entry_time": self.entry_time.isoformat(),
            "exit_time": self.exit_time.isoformat(),
            "side": self.side,
            "entry_price": self.entry_price,
            "exit_price": self.exit_price,
            "quantity": self.quantity,
            "fees": self.fees,
            "net_pnl": self.net_pnl,
            "exit_reason": self.exit_reason,
        }


@dataclass
class _OpenPosition:
    entry_time: datetime
    entry_price: float
    quantity: float
    fees_paid: float
    stop_price: float | None
    side: str


@dataclass
class BacktestReport:
    """Relatorio completo e serializavel de um backtest."""

    strategy: str
    symbol: str
    timeframe: str
    initial_cash: float
    final_equity: float
    trades: list
    equity_curve: list
    metrics: dict
    cost_model: dict
    config_hash: str
    warnings: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "strategy": self.strategy,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "initial_cash": self.initial_cash,
            "final_equity": self.final_equity,
            "trades": [t.to_dict() for t in self.trades],
            "equity_curve": [
                [moment.isoformat(), value]
                for moment, value in self.equity_curve
            ],
            "metrics": self.metrics,
            "cost_model": self.cost_model,
            "config_hash": self.config_hash,
            "warnings": list(self.warnings),
        }


class Backtester:
    """Executa uma Strategy sobre uma serie de barras validadas."""

    def __init__(self, cost_model: CostModel | None = None,
                 initial_cash: float = 10_000.0):
        if (isinstance(initial_cash, bool)
                or not isinstance(initial_cash, Real)):
            raise ValueError("initial_cash deve ser numerico")
        try:
            initial_cash = float(initial_cash)
        except (OverflowError, TypeError, ValueError):
            raise ValueError("initial_cash deve ser finito") from None
        if not isfinite(initial_cash) or initial_cash <= 0:
            raise ValueError("initial_cash deve ser positivo e finito")
        self.cost_model = cost_model or CostModel()
        self.initial_cash = initial_cash

    @staticmethod
    def _validate_bars(bars: list) -> None:
        if not bars:
            raise ValueError("bars vazio: backtest exige dados")
        previous = None
        expected_symbol = None
        expected_timeframe = None
        for index, bar in enumerate(bars):
            if not isinstance(bar, Bar):
                raise ValueError(f"bars[{index}] nao e um Bar valido")
            if previous is not None and bar.open_time <= previous:
                raise ValueError(
                    "bars devem estar em ordem cronologica estrita "
                    "sem timestamps duplicados"
                )
            if expected_symbol is None:
                expected_symbol = bar.symbol
                expected_timeframe = bar.timeframe
            elif (bar.symbol != expected_symbol
                  or bar.timeframe != expected_timeframe):
                raise ValueError(
                    "um backtest deve conter um unico ativo e timeframe"
                )
            previous = bar.open_time

    def run(
        self,
        strategy: Strategy,
        bars: list,
        *,
        symbol: str = "SYMBOL",
        timeframe: str = "1h",
        stop_percent: float | None = None,
    ) -> BacktestReport:
        self._validate_bars(bars)
        if not isinstance(strategy, Strategy):
            raise ValueError("strategy deve implementar Strategy")
        if stop_percent is not None:
            if (isinstance(stop_percent, bool)
                    or not isinstance(stop_percent, Real)):
                raise ValueError("stop_percent deve ser numerico")
            try:
                stop_percent = float(stop_percent)
            except (OverflowError, TypeError, ValueError):
                raise ValueError("stop_percent deve ser finito") from None
            if not isfinite(stop_percent) or not 0 < stop_percent < 100:
                raise ValueError("stop_percent deve estar entre 0 e 100")

        cash = self.initial_cash
        position: _OpenPosition | None = None
        trades: list = []
        equity_curve: list = []
        warnings: list = []

        for index, bar in enumerate(bars):
            # 1) stop intrabar, tratando gaps de maneira conservadora.
            if position is not None and position.stop_price is not None:
                stop = position.stop_price
                hit = (
                    bar.low <= stop if position.side == "LONG"
                    else bar.high >= stop
                )
                if hit:
                    if position.side == "LONG":
                        raw_fill = min(stop, bar.open)
                        fill = self.cost_model.effective_sell_price(raw_fill)
                    else:
                        raw_fill = max(stop, bar.open)
                        fill = self.cost_model.effective_buy_price(raw_fill)
                    cash, trade = self._close_position(
                        position, fill, bar.open_time, "STOP", cash
                    )
                    trades.append(trade)
                    position = None

            # 2) sinal usa apenas dados ate a barra atual.
            signal = strategy.evaluate(bars, index)
            if not isinstance(signal, Signal):
                raise ValueError("Strategy.evaluate deve retornar Signal")

            # 3) execucao no fechamento. Sinal oposto fecha, sem flip
            # automatico na mesma barra para evitar dupla exposicao ambigua.
            if (position is None and signal.action in ("LONG", "SHORT")
                    and index < len(bars) - 1):
                # Nao abre no ultimo fechamento: nao existe barra posterior
                # para representar uma execucao/holding real; abrir e fechar
                # no mesmo timestamp criaria um trade artificial.
                position = self._open_position(
                    bar.close, bar.open_time, cash, signal.action,
                    stop_percent=stop_percent,
                )
                entry_notional = position.quantity * position.entry_price
                entry_fee = self.cost_model.fee(entry_notional)
                position.fees_paid = entry_fee
                cash -= entry_notional + entry_fee  # collateral / capital
            elif position is not None and (
                signal.action == "FLAT" or signal.action != position.side
            ):
                if position.side == "LONG":
                    fill = self.cost_model.effective_sell_price(bar.close)
                else:
                    fill = self.cost_model.effective_buy_price(bar.close)
                cash, trade = self._close_position(
                    position, fill, bar.open_time, "SIGNAL", cash
                )
                trades.append(trade)
                position = None

            # 4) mark-to-market. Para SHORT o notional fica reservado e
            # a variacao (entry - mark) e adicionada ao equity.
            equity = cash
            if position is not None:
                if position.side == "LONG":
                    equity += position.quantity * bar.close
                else:
                    entry_notional = position.quantity * position.entry_price
                    equity += entry_notional + (
                        position.entry_price - bar.close
                    ) * position.quantity
            equity_curve.append((bar.open_time, equity))

        # Encerramento forcado da ultima posicao.
        if position is not None:
            last = bars[-1]
            fill = (
                self.cost_model.effective_sell_price(last.close)
                if position.side == "LONG"
                else self.cost_model.effective_buy_price(last.close)
            )
            cash, trade = self._close_position(
                position, fill, last.open_time, "END", cash
            )
            trades.append(trade)
            equity_curve[-1] = (last.open_time, cash)
            if cash < 0:
                warnings.append(
                    "SHORT_LOSS_EXCEEDS_COLLATERAL: perda simulada excedeu "
                    "o colateral 1:1; liquidacao/funding de exchange nao modelados"
                )

        final_equity = equity_curve[-1][1]
        metrics = compute_metrics(
            trades, [value for _, value in equity_curve],
            self.initial_cash, timeframe,
        )
        report = BacktestReport(
            strategy=strategy.name,
            symbol=symbol,
            timeframe=timeframe,
            initial_cash=self.initial_cash,
            final_equity=final_equity,
            trades=trades,
            equity_curve=equity_curve,
            metrics=metrics,
            cost_model=self.cost_model.to_dict(),
            config_hash="",
            warnings=warnings,
        )
        report.config_hash = config_hash(
            {
                "strategy": strategy.name,
                "params": vars(strategy) if hasattr(strategy, "__dict__")
                else {},
                "symbol": symbol,
                "timeframe": timeframe,
                "stop_percent": stop_percent,
                "costs": self.cost_model.to_dict(),
                "initial_cash": self.initial_cash,
            }
        )
        return report

    def _open_position(
        self, price: float, when: datetime, cash: float, side: str,
        *, stop_percent: float | None,
    ) -> _OpenPosition:
        fill = (
            self.cost_model.effective_buy_price(price)
            if side == "LONG"
            else self.cost_model.effective_sell_price(price)
        )
        quantity = cash / (fill * (1 + self.cost_model.maker_fee))
        stop_price = None
        if stop_percent is not None:
            stop_price = (
                fill * (1 - stop_percent / 100.0)
                if side == "LONG"
                else fill * (1 + stop_percent / 100.0)
            )
        return _OpenPosition(
            entry_time=when,
            entry_price=fill,
            quantity=quantity,
            fees_paid=0.0,
            stop_price=stop_price,
            side=side,
        )

    def _close_position(
        self, position: _OpenPosition, fill: float, when: datetime,
        reason: str, cash: float,
    ):
        exit_notional = position.quantity * fill
        exit_fee = self.cost_model.fee(exit_notional)
        entry_notional = position.entry_price * position.quantity
        if position.side == "LONG":
            cash_after = exit_notional - exit_fee
            gross_pnl = exit_notional - entry_notional
        else:
            # Devolve o colateral reservado e liquida lucro/prejuizo do short.
            gross_pnl = entry_notional - exit_notional
            cash_after = entry_notional + gross_pnl - exit_fee
        fees = position.fees_paid + exit_fee
        net_pnl = gross_pnl - fees
        trade = Trade(
            entry_time=position.entry_time,
            exit_time=when,
            side=position.side,
            entry_price=position.entry_price,
            exit_price=fill,
            quantity=position.quantity,
            fees=fees,
            net_pnl=net_pnl,
            exit_reason=reason,
        )
        return cash + cash_after, trade
