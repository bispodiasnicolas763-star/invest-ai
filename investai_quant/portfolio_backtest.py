"""Backtest multiativo com caixa compartilhado e alocacao deterministica.

O motor trabalha com um timeframe comum, barras assincronas em calendario
(uniao dos timestamps), caixa sem alavancagem e reserva 1:1 para SHORT.
Nao modela borrow, funding, liquidacao, impacto de mercado ou custos por venue.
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
class PortfolioTrade:
    symbol: str
    entry_time: datetime
    exit_time: datetime
    side: str
    entry_price: float
    exit_price: float
    quantity: float
    fees: float
    net_pnl: float
    exit_reason: str

    def to_dict(self):
        return {
            "symbol": self.symbol,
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
class PortfolioBacktestReport:
    strategies: dict
    symbols: list
    timeframe: str
    initial_cash: float
    final_equity: float
    trades: list
    equity_curve: list
    metrics: dict
    cost_model: dict
    max_position_pct: float
    max_gross_exposure_pct: float
    max_positions: int
    config_hash: str
    warnings: list = field(default_factory=list)

    def to_dict(self):
        return {
            "strategies": dict(self.strategies),
            "symbols": list(self.symbols),
            "timeframe": self.timeframe,
            "initial_cash": self.initial_cash,
            "final_equity": self.final_equity,
            "trades": [trade.to_dict() for trade in self.trades],
            "equity_curve": [[when.isoformat(), value]
                             for when, value in self.equity_curve],
            "metrics": self.metrics,
            "cost_model": dict(self.cost_model),
            "max_position_pct": self.max_position_pct,
            "max_gross_exposure_pct": self.max_gross_exposure_pct,
            "max_positions": self.max_positions,
            "config_hash": self.config_hash,
            "warnings": list(self.warnings),
        }


@dataclass
class _Position:
    symbol: str
    entry_time: datetime
    entry_price: float
    quantity: float
    entry_fee: float
    stop_price: float | None
    side: str

    @property
    def notional(self):
        return self.entry_price * self.quantity


class PortfolioBacktester:
    """Executa varias estrategias sobre um caixa compartilhado.

    No mesmo timestamp, fecha posicoes existentes antes de abrir novas.
    Novas entradas recebem orcamento igual, limitado por `max_position_pct`;
    desempate de prioridade usa forca do sinal e depois simbolo.
    """

    def __init__(self, cost_model: CostModel | None = None,
                 initial_cash: float = 10_000.0, *,
                 max_position_pct: float = 25.0,
                 max_gross_exposure_pct: float = 100.0,
                 max_positions: int = 4):
        self.cost_model = cost_model or CostModel()
        self.initial_cash = self._number("initial_cash", initial_cash)
        self.max_position_pct = self._number("max_position_pct", max_position_pct)
        self.max_gross_exposure_pct = self._number(
            "max_gross_exposure_pct", max_gross_exposure_pct
        )
        if self.initial_cash <= 0:
            raise ValueError("initial_cash deve ser positivo")
        if not 0 < self.max_position_pct <= 100:
            raise ValueError("max_position_pct deve estar em (0, 100]")
        if not 0 < self.max_gross_exposure_pct <= 100:
            raise ValueError("max_gross_exposure_pct deve estar em (0, 100]")
        if (isinstance(max_positions, bool) or not isinstance(max_positions, int)
                or max_positions < 1):
            raise ValueError("max_positions deve ser inteiro >= 1")
        self.max_positions = max_positions

    @staticmethod
    def _number(name, value):
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError(f"{name} deve ser numerico e finito")
        try:
            result = float(value)
        except (OverflowError, TypeError, ValueError):
            raise ValueError(f"{name} deve ser finito") from None
        if not isfinite(result):
            raise ValueError(f"{name} deve ser finito")
        return result

    @classmethod
    def _validate_inputs(cls, strategies, bars_by_symbol):
        if not isinstance(strategies, dict) or not strategies:
            raise ValueError("strategies deve ser dict nao-vazio")
        if not isinstance(bars_by_symbol, dict) or not bars_by_symbol:
            raise ValueError("bars_by_symbol deve ser dict nao-vazio")
        if set(strategies) != set(bars_by_symbol):
            raise ValueError("strategies e bars_by_symbol devem ter as mesmas chaves")
        timeframe = None
        normalized = {}
        for symbol in sorted(bars_by_symbol):
            if not isinstance(symbol, str) or not symbol.strip():
                raise ValueError("simbolo invalido")
            strategy = strategies[symbol]
            if not isinstance(strategy, Strategy):
                raise ValueError(f"strategy de {symbol} deve implementar Strategy")
            bars = bars_by_symbol[symbol]
            if not isinstance(bars, (list, tuple)) or not bars:
                raise ValueError(f"serie vazia/invalida para {symbol}")
            previous = None
            checked = list(bars)
            for index, bar in enumerate(checked):
                if not isinstance(bar, Bar) or bar.symbol != symbol:
                    raise ValueError(f"barra {index} nao pertence a {symbol}")
                if previous is not None and bar.open_time <= previous:
                    raise ValueError(f"barras de {symbol} fora de ordem/duplicadas")
                if timeframe is None:
                    timeframe = bar.timeframe
                elif bar.timeframe != timeframe:
                    raise ValueError("todos os ativos devem usar o mesmo timeframe")
                previous = bar.open_time
            normalized[symbol] = checked
        return normalized, timeframe

    def _quantity_for_budget(self, budget, price):
        """Maior quantidade cuja garantia + taxa cabe no orcamento."""
        if budget <= self.cost_model.min_fee:
            return 0.0
        low, high = 0.0, budget / price
        for _ in range(80):
            mid = (low + high) / 2.0
            notional = mid * price
            total = notional + self.cost_model.fee(notional)
            if total <= budget:
                low = mid
            else:
                high = mid
        return low

    def _close(self, position, raw_price, when, reason, cash):
        fill = (self.cost_model.effective_sell_price(raw_price)
                if position.side == "LONG"
                else self.cost_model.effective_buy_price(raw_price))
        exit_notional = position.quantity * fill
        exit_fee = self.cost_model.fee(exit_notional)
        if position.side == "LONG":
            gross = exit_notional - position.notional
            returned = exit_notional - exit_fee
        else:
            gross = position.notional - exit_notional
            returned = position.notional + gross - exit_fee
        trade = PortfolioTrade(
            symbol=position.symbol, entry_time=position.entry_time,
            exit_time=when, side=position.side,
            entry_price=position.entry_price, exit_price=fill,
            quantity=position.quantity,
            fees=position.entry_fee + exit_fee,
            net_pnl=gross - position.entry_fee - exit_fee,
            exit_reason=reason,
        )
        return cash + returned, trade

    def run(self, strategies: dict, bars_by_symbol: dict, *,
            stop_percent: float | None = None) -> PortfolioBacktestReport:
        series, timeframe = self._validate_inputs(strategies, bars_by_symbol)
        if stop_percent is not None:
            stop_percent = self._number("stop_percent", stop_percent)
            if not 0 < stop_percent < 100:
                raise ValueError("stop_percent deve estar entre 0 e 100")

        by_time = {}
        for symbol, bars in series.items():
            for index, bar in enumerate(bars):
                by_time.setdefault(bar.open_time, {})[symbol] = (index, bar)
        timestamps = sorted(by_time)
        positions = {}
        last_prices = {}
        histories = {symbol: [] for symbol in series}
        cash = self.initial_cash
        trades = []
        equity_curve = []
        warnings = [
            "SHORT usa colateral 1:1; borrow/funding/liquidacao nao modelados",
            "Modelo de custos uniforme; slippage/impacto e liquidez por ativo nao modelados",
            "Amostragem usa uniao de timestamps; metricas anualizadas assumem "
            "passo regular e podem ser enviesadas em mercados assincronos/feriados",
        ]

        for when in timestamps:
            current = by_time[when]
            signals = {}
            closed_this_bar = set()

            # Atualiza historicos e precos antes de avaliar, sem expor barras futuras.
            for symbol in sorted(current):
                index, bar = current[symbol]
                histories[symbol].append(bar)
                last_prices[symbol] = bar.close

            # Stops intrabar e gaps: sempre processados antes de sinais.
            for symbol in sorted(list(positions)):
                if symbol not in current:
                    continue
                _, bar = current[symbol]
                position = positions[symbol]
                stop = position.stop_price
                hit = stop is not None and (
                    bar.low <= stop if position.side == "LONG"
                    else bar.high >= stop
                )
                if hit:
                    raw_fill = (min(stop, bar.open) if position.side == "LONG"
                                else max(stop, bar.open))
                    cash, trade = self._close(position, raw_fill, when, "STOP", cash)
                    trades.append(trade)
                    del positions[symbol]
                    closed_this_bar.add(symbol)

            # Sinais usam apenas o historico acumulado daquele ativo.
            for symbol in sorted(current):
                signal = strategies[symbol].evaluate(
                    histories[symbol], len(histories[symbol]) - 1
                )
                if not isinstance(signal, Signal):
                    raise ValueError(f"Strategy de {symbol} nao retornou Signal")
                strength = self._number(f"signal[{symbol}].strength", signal.strength)
                if not 0 <= strength <= 100:
                    raise ValueError(f"Forca do sinal de {symbol} deve estar entre 0 e 100")
                signals[symbol] = signal

            # Saidas por sinal antes de novas entradas.
            for symbol in sorted(list(positions)):
                if symbol not in current:
                    continue
                signal = signals[symbol]
                position = positions[symbol]
                if signal.action == "FLAT" or signal.action != position.side:
                    cash, trade = self._close(
                        position, current[symbol][1].close, when, "SIGNAL", cash
                    )
                    trades.append(trade)
                    del positions[symbol]
                    closed_this_bar.add(symbol)

            candidates = []
            for symbol, signal in signals.items():
                index, bar = current[symbol]
                if (symbol not in positions and symbol not in closed_this_bar
                        and signal.action in ("LONG", "SHORT")
                        and index < len(series[symbol]) - 1):
                    candidates.append((symbol, signal, bar))
            candidates.sort(key=lambda item: (-item[1].strength, item[0]))
            slots = max(0, self.max_positions - len(positions))
            selected = candidates[:slots]

            for offset, (symbol, signal, bar) in enumerate(selected):
                remaining = len(selected) - offset
                equity_before = cash
                for open_symbol, open_position in positions.items():
                    mark = last_prices[open_symbol]
                    if open_position.side == "LONG":
                        equity_before += open_position.quantity * mark
                    else:
                        equity_before += open_position.notional + (
                            open_position.entry_price - mark
                        ) * open_position.quantity
                allocation_cap = equity_before * self.max_position_pct / 100.0
                current_gross = sum(
                    open_position.quantity * last_prices[open_symbol]
                    for open_symbol, open_position in positions.items()
                )
                gross_cap = (
                    equity_before * self.max_gross_exposure_pct / 100.0
                    - current_gross
                )
                budget = min(cash / remaining, allocation_cap, max(0.0, gross_cap))
                side = signal.action
                entry = (self.cost_model.effective_buy_price(bar.close)
                         if side == "LONG"
                         else self.cost_model.effective_sell_price(bar.close))
                quantity = self._quantity_for_budget(budget, entry)
                if quantity <= 0:
                    continue
                notional = quantity * entry
                entry_fee = self.cost_model.fee(notional)
                required = notional + entry_fee
                if required > cash + max(1e-10, abs(cash) * 1e-12):
                    continue
                stop = None
                if stop_percent is not None:
                    stop = (entry * (1 - stop_percent / 100.0)
                            if side == "LONG"
                            else entry * (1 + stop_percent / 100.0))
                positions[symbol] = _Position(
                    symbol=symbol, entry_time=when, entry_price=entry,
                    quantity=quantity, entry_fee=entry_fee,
                    stop_price=stop, side=side,
                )
                cash -= required
                if cash < 0 and cash > -1e-8:
                    cash = 0.0

            # Ativo chega ao fim de sua amostra: encerra no ultimo close disponivel.
            for symbol in sorted(list(positions)):
                if symbol in current and current[symbol][0] == len(series[symbol]) - 1:
                    cash, trade = self._close(
                        positions[symbol], current[symbol][1].close,
                        when, "END", cash,
                    )
                    trades.append(trade)
                    del positions[symbol]

            equity = cash
            for symbol, position in positions.items():
                mark = last_prices[symbol]
                if position.side == "LONG":
                    equity += position.quantity * mark
                else:
                    equity += position.notional + (
                        position.entry_price - mark
                    ) * position.quantity
            if not isfinite(equity):
                raise ValueError("equity da carteira excedeu faixa numerica")
            equity_curve.append((when, equity))
            if cash < 0 and not any("SHORT_LOSS_EXCEEDS_COLLATERAL" in item for item in warnings):
                warnings.append(
                    "SHORT_LOSS_EXCEEDS_COLLATERAL: perdas de short excederam "
                    "o colateral reservado; liquidacao nao modelada"
                )

        final_equity = equity_curve[-1][1]
        values = [value for _, value in equity_curve]
        metrics = compute_metrics(trades, values, self.initial_cash, timeframe)
        strategy_names = {symbol: strategy.name
                          for symbol, strategy in strategies.items()}
        config = {
            "strategies": strategy_names,
            "symbols": sorted(series),
            "timeframe": timeframe,
            "stop_percent": stop_percent,
            "max_position_pct": self.max_position_pct,
            "max_gross_exposure_pct": self.max_gross_exposure_pct,
            "max_positions": self.max_positions,
            "cost_model": self.cost_model.to_dict(),
            "initial_cash": self.initial_cash,
        }
        return PortfolioBacktestReport(
            strategies=strategy_names, symbols=sorted(series),
            timeframe=timeframe, initial_cash=self.initial_cash,
            final_equity=final_equity, trades=trades,
            equity_curve=equity_curve, metrics=metrics,
            cost_model=self.cost_model.to_dict(),
            max_position_pct=self.max_position_pct,
            max_gross_exposure_pct=self.max_gross_exposure_pct,
            max_positions=self.max_positions,
            config_hash=config_hash(config), warnings=warnings,
        )
