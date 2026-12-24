"""Backtester deterministico com taxas, slippage e stops.

Ordem de processamento por barra (conservadora, sem look-ahead):
1. Se em posicao: stop checado contra low/high da barra (com gap:
   executa na abertura, pior que o stop). Stops podem ser ATINGIDOS,
   mas nunca "afastados" pelo strategy (regra do legado).
2. Sinal da estrategia calculado com informacoes ATE a barra atual.
3. Execucao do sinal no fechamento da barra (com slippage + taxa).
4. Mark-to-market do equity no fechamento.

O backtest NUNCA autoriza operacoes reais — e uma simulacao offline.
"""

from dataclasses import dataclass, field
from datetime import datetime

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


@dataclass
class BacktestReport:
    """Relatorio completo e serializavel de um backtest."""

    strategy: str
    symbol: str
    timeframe: str
    initial_cash: float
    final_equity: float
    trades: list
    equity_curve: list  # [(datetime, float)]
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
    """Executa uma Strategy sobre uma serie de barras."""

    def __init__(self, cost_model: CostModel | None = None,
                 initial_cash: float = 10_000.0):
        if initial_cash <= 0:
            raise ValueError("initial_cash deve ser > 0")
        self.cost_model = cost_model or CostModel()
        self.initial_cash = float(initial_cash)

    def run(
        self,
        strategy: Strategy,
        bars: list,
        *,
        symbol: str = "SYMBOL",
        timeframe: str = "1h",
        stop_percent: float | None = None,
    ) -> BacktestReport:
        if not bars:
            raise ValueError("bars vazio: backtest exige dados")
        if stop_percent is not None and not 0 < stop_percent < 100:
            raise ValueError("stop_percent deve estar entre 0 e 100")

        cash = self.initial_cash
        position: _OpenPosition | None = None
        trades: list = []
        equity_curve: list = []
        warnings: list = []

        for index, bar in enumerate(bars):
            # 1) stop intrabar (conservador: gap executa na abertura)
            if position is not None and position.stop_price is not None:
                stop = position.stop_price
                if bar.low <= stop:
                    fill_raw = stop if bar.open > stop else bar.open
                    fill = self.cost_model.effective_sell_price(fill_raw)
                    cash, trade = self._close_position(
                        position, fill, bar.open_time, "STOP"
                    )
                    trades.append(trade)
                    position = None

            # 2) sinal com dados ate esta barra (sem look-ahead)
            signal: Signal = strategy.evaluate(bars, index)

            # 3) execucao no fechamento
            if position is None and signal.action == "LONG":
                position = self._open_position(
                    bar.close, bar.open_time, cash
                )
                entry_notional = (
                    position.quantity * position.entry_price
                )
                entry_fee = self.cost_model.fee(entry_notional)
                position.fees_paid = entry_fee
                if stop_percent is not None:
                    position.stop_price = position.entry_price * (
                        1 - stop_percent / 100.0
                    )
                cash -= entry_notional + entry_fee
            elif position is not None and signal.action == "FLAT":
                fill = self.cost_model.effective_sell_price(bar.close)
                cash, trade = self._close_position(
                    position, fill, bar.open_time, "SIGNAL"
                )
                trades.append(trade)
                position = None

            # 4) mark-to-market
            equity = cash
            if position is not None:
                equity += position.quantity * bar.close
            equity_curve.append((bar.open_time, equity))

        # encerramento forcado na ultima barra
        if position is not None:
            last = bars[-1]
            fill = self.cost_model.effective_sell_price(last.close)
            cash, trade = self._close_position(
                position, fill, last.open_time, "END"
            )
            trades.append(trade)
            position = None
            equity_curve[-1] = (last.open_time, cash)

        final_equity = equity_curve[-1][1]
        metrics = compute_metrics(
            trades, [v for _, v in equity_curve],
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

    # --------------------------------------------------------------- #
    def _open_position(self, price: float, when: datetime,
                       cash: float) -> _OpenPosition:
        fill = self.cost_model.effective_buy_price(price)
        quantity = cash / (fill * (1 + self.cost_model.maker_fee))
        return _OpenPosition(
            entry_time=when,
            entry_price=fill,
            quantity=quantity,
            fees_paid=0.0,
            stop_price=None,
        )

    def _close_position(self, position: _OpenPosition, fill: float,
                        when: datetime, reason: str):
        proceeds = position.quantity * fill
        exit_fee = self.cost_model.fee(proceeds)
        cash_in = proceeds - exit_fee
        entry_notional = position.entry_price * position.quantity
        entry_fee = position.fees_paid
        fees = entry_fee + exit_fee
        net_pnl = cash_in - (
            entry_notional + entry_fee
        )
        trade = Trade(
            entry_time=position.entry_time,
            exit_time=when,
            side="LONG",
            entry_price=position.entry_price,
            exit_price=fill,
            quantity=position.quantity,
            fees=fees,
            net_pnl=net_pnl,
            exit_reason=reason,
        )
        return cash_in, trade
