"""Dimensionamento de posicoes (SUGESTAO — nao aplica em contas).

Nunca modifica saldos nem posicoes: produz numeros para quem decide
(humano/orquestrador). A aprovacao final e sempre do Risk Gate
legado (`RiskManager.evaluate`), que mantem o calculo oficial de
quantidade (quantidade_calculada).
"""


def atr_position_size(
    balance: float,
    risk_percent: float,
    entry_price: float,
    stop_price: float,
    max_notional_percent: float = 100.0,
) -> dict:
    """Tamanho de posicao riscando `risk_percent` do saldo no stop.

    qty = (balance * risk%) / distancia(entry, stop), com teto de
    notional (`max_notional_percent`% do saldo).
    """
    if balance <= 0:
        raise ValueError("balance deve ser > 0")
    if not 0 < risk_percent <= 100:
        raise ValueError("risk_percent deve estar em (0, 100]")
    if entry_price <= 0 or stop_price <= 0:
        raise ValueError("precos devem ser > 0")
    if stop_price >= entry_price:
        raise ValueError(
            "stop deve ficar ABAIXO da entrada para compra "
            "(LONG); para venda use stop acima"
        )
    if not 0 < max_notional_percent <= 100:
        raise ValueError("max_notional_percent deve estar em (0, 100]")

    risk_amount = balance * (risk_percent / 100.0)
    distance = entry_price - stop_price
    quantity = risk_amount / distance
    notional = quantity * entry_price

    capped = False
    max_notional = balance * (max_notional_percent / 100.0)
    if notional > max_notional:
        quantity = max_notional / entry_price
        notional = max_notional
        capped = True

    return {
        "quantity": quantity,
        "risk_amount": risk_amount,
        "notional": notional,
        "capped": capped,
        "stop_distance": distance,
    }


def kelly_fraction(win_rate: float, payoff_ratio: float) -> float:
    """Fracao de Kelly: f* = p - (1-p)/b (nunca negativa).

    win_rate em [0,1]; payoff_ratio = ganho medio / perda media (>0).
    Retorna 0.0 quando a conta nao e favoravel.
    """
    if not 0 <= win_rate <= 1:
        raise ValueError("win_rate deve estar em [0, 1]")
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
) -> dict:
    """Stop derivado de ATR (atr_multiple x ATR) + sizing padrao."""
    if atr_value <= 0:
        raise ValueError("atr_value deve ser > 0")
    if atr_multiple <= 0:
        raise ValueError("atr_multiple deve ser > 0")
    stop_price = price - (atr_value * atr_multiple)
    if stop_price <= 0:
        raise ValueError(
            "stop derivado de ATR <= 0: reduza atr_multiple"
        )
    return atr_position_size(
        balance=balance,
        risk_percent=risk_percent,
        entry_price=price,
        stop_price=stop_price,
        max_notional_percent=max_notional_percent,
    )
