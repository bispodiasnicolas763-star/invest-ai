"""Dimensionamento de posicoes (SUGESTAO — nao aplica em contas).

Nunca modifica saldos nem posicoes: produz numeros para quem decide
(humano/orquestrador). A aprovacao final e sempre do Risk Gate
legado (`RiskManager.evaluate`), que mantem o calculo oficial.

LONG e SHORT usam a mesma regra de risco monetario: quantidade =
(saldo * risco percentual) / distancia absoluta ate o stop. O limite
de notional continua sendo aplicado antes de devolver a sugestao.
"""

from math import isfinite
from numbers import Real


_VALID_SIDES = frozenset({"LONG", "SHORT"})


def _finite_number(name: str, value) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} deve ser numerico")
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{name} deve ser finito") from None
    if not isfinite(number):
        raise ValueError(f"{name} deve ser finito")
    return number


def atr_position_size(
    balance: float,
    risk_percent: float,
    entry_price: float,
    stop_price: float,
    max_notional_percent: float = 100.0,
    side: str = "LONG",
) -> dict:
    """Tamanho de posicao limitado pelo risco no stop e pelo notional.

    Para LONG, o stop deve ficar abaixo da entrada. Para SHORT, acima.
    """
    balance = _finite_number("balance", balance)
    risk_percent = _finite_number("risk_percent", risk_percent)
    entry_price = _finite_number("entry_price", entry_price)
    stop_price = _finite_number("stop_price", stop_price)
    max_notional_percent = _finite_number(
        "max_notional_percent", max_notional_percent
    )
    if not isinstance(side, str) or side not in _VALID_SIDES:
        raise ValueError("side deve ser LONG ou SHORT")
    if balance <= 0:
        raise ValueError("balance deve ser > 0")
    if not 0 < risk_percent <= 100:
        raise ValueError("risk_percent deve estar em (0, 100]")
    if entry_price <= 0 or stop_price <= 0:
        raise ValueError("precos devem ser > 0")
    if side == "LONG" and stop_price >= entry_price:
        raise ValueError("LONG exige stop abaixo da entrada")
    if side == "SHORT" and stop_price <= entry_price:
        raise ValueError("SHORT exige stop acima da entrada")
    if not 0 < max_notional_percent <= 100:
        raise ValueError("max_notional_percent deve estar em (0, 100]")

    risk_amount = balance * (risk_percent / 100.0)
    distance = abs(entry_price - stop_price)
    quantity = risk_amount / distance
    notional = quantity * entry_price

    capped = False
    max_notional = balance * (max_notional_percent / 100.0)
    if notional > max_notional:
        quantity = max_notional / entry_price
        notional = max_notional
        capped = True

    return {
        "side": side,
        "quantity": quantity,
        "risk_amount": risk_amount,
        "notional": notional,
        "capped": capped,
        "stop_distance": distance,
    }


def kelly_fraction(win_rate: float, payoff_ratio: float) -> float:
    """Fracao de Kelly: f* = p - (1-p)/b (nunca negativa)."""
    win_rate = _finite_number("win_rate", win_rate)
    payoff_ratio = _finite_number("payoff_ratio", payoff_ratio)
    if not 0 <= win_rate <= 1:
        raise ValueError("win_rate deve estar em [0,1]")
    if payoff_ratio <= 0:
        raise ValueError("payoff_ratio deve ser > 0")
    fraction = win_rate - (1 - win_rate) / payoff_ratio
    return max(fraction, 0.0)


def kelly_position_size(
    balance: float,
    win_rate: float,
    payoff_ratio: float,
    price: float,
    cap_fraction: float = 0.05,
) -> dict:
    """Notional por Kelly com teto (padrao: 5% do saldo)."""
    balance = _finite_number("balance", balance)
    price = _finite_number("price", price)
    cap_fraction = _finite_number("cap_fraction", cap_fraction)
    if balance <= 0:
        raise ValueError("balance deve ser > 0")
    if price <= 0:
        raise ValueError("price deve ser > 0")
    if not 0 < cap_fraction <= 1:
        raise ValueError("cap_fraction deve estar em (0, 1]")

    raw = kelly_fraction(win_rate, payoff_ratio)
    applied = min(raw, cap_fraction)
    notional = balance * applied
    return {
        "fraction_raw": raw,
        "fraction_applied": applied,
        "capped": raw > cap_fraction,
        "notional": notional,
        "quantity": notional / price,
    }


def volatility_position_size(
    balance: float,
    risk_percent: float,
    price: float,
    atr_value: float,
    atr_multiple: float = 2.0,
    max_notional_percent: float = 100.0,
    side: str = "LONG",
) -> dict:
    """Stop derivado de ATR e sizing para LONG ou SHORT."""
    price = _finite_number("price", price)
    atr_value = _finite_number("atr_value", atr_value)
    atr_multiple = _finite_number("atr_multiple", atr_multiple)
    if price <= 0:
        raise ValueError("price deve ser > 0")
    if atr_value <= 0:
        raise ValueError("atr_value deve ser > 0")
    if atr_multiple <= 0:
        raise ValueError("atr_multiple deve ser > 0")
    if not isinstance(side, str) or side not in _VALID_SIDES:
        raise ValueError("side deve ser LONG ou SHORT")
    distance = atr_value * atr_multiple
    stop_price = (
        price - distance if side == "LONG" else price + distance
    )
    if stop_price <= 0:
        raise ValueError("stop derivado de ATR <= 0: reduza atr_multiple")
    return atr_position_size(
        balance=balance,
        risk_percent=risk_percent,
        entry_price=price,
        stop_price=stop_price,
        max_notional_percent=max_notional_percent,
        side=side,
    )
