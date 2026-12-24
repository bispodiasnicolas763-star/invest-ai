"""Gera tests/fixtures/core-parity.json com a saída das classes reais do núcleo.

Somente leitura: não grava bytecode no repositório e usa bancos SQLite em pasta temporária.
Uso, na raiz do repositório:
    python frontend/tests/generate_parity.py
"""
import json
import os
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "fixtures" / "core-parity.json"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
os.chdir(tempfile.mkdtemp(prefix="investai-parity-"))

from config import settings  # noqa: E402
from core.decision.engine import DecisionEngine  # noqa: E402
from core.intelligence.atr import AverageTrueRange  # noqa: E402
from core.intelligence.market import MarketIntelligence  # noqa: E402
from core.intelligence.strategy import StrategyLab  # noqa: E402
from core.risk.manager import RiskManager  # noqa: E402
from simulation.engine import SimulationEngine, SimulationError  # noqa: E402

rng = random.Random(20260630)


def bars(n):
    price = 10 ** rng.uniform(-0.5, 4.8)
    drift, vol = rng.uniform(-0.004, 0.004), rng.uniform(0.002, 0.02)
    out = []
    for _ in range(n):
        close = price * (1 + rng.gauss(drift, vol))
        high = max(price, close) * (1 + abs(rng.gauss(0, vol / 3)))
        low = min(price, close) * (1 - abs(rng.gauss(0, vol / 3)))
        out.append({"open": price, "high": high, "low": low, "close": close})
        price = close
    return out


def analysis_case():
    b = [{k: round(v, 8) for k, v in x.items()} for x in bars(rng.randint(30, 60))]
    prices = [x["close"] for x in b]
    market = MarketIntelligence().analyze(prices)
    strategy = StrategyLab().evaluate(prices)
    decision = DecisionEngine().evaluate("BTCUSDT", {**market, "sinal": strategy["sinal"], "regime": strategy["regime"]})
    return {"bars": b, "market": market, "strategy": strategy, "decision": decision, "atr": AverageTrueRange.calculate(b, 14)}


def risk_case(k):
    engine = SimulationEngine(database_path=f"r{k}.db")
    price = round(10 ** rng.uniform(0, 4.8), 4)
    steps = []
    for _ in range(rng.randint(1, 6)):
        side = rng.choice(["LONG", "SHORT"])
        entry = price * rng.uniform(0.97, 1.03)
        stop = entry * (1 + rng.uniform(0.003, 0.06) * (-1 if side == "LONG" else 1))
        asset = f"A{len(steps)}"
        risk = RiskManager(capital=1000, simulation_engine=engine).evaluate(entry=entry, stop=stop, side=side)
        step = {"asset": asset, "side": side, "entry": entry, "stop": stop, "risk": risk, "error": None, "close": None}
        steps.append(step)
        if risk["status"] != "APROVADO_PARA_SIMULACAO":
            continue
        try:
            opened = engine.open_position(asset, side, risk["quantidade_calculada"], entry, stop)
        except (SimulationError, ValueError) as error:
            step["error"] = str(error)
            continue
        if rng.random() < 0.6:
            step["close"] = entry * rng.uniform(0.9, 1.06)
            engine.close_position(opened["id"], step["close"])
    marks = {s["asset"]: s["entry"] * 1.01 for s in steps}
    valuation = engine.get_account_valuation(marks)
    keep = ("cash_balance", "reserved_exposure", "realized_net_pnl", "unrealized_net_pnl", "equity", "open_positions", "closed_positions")
    return {"steps": steps, "marks": marks, "valuation": {key: valuation[key] for key in keep}, "daily": engine.get_daily_realized_pnl()}


data = {
    "settings": {k: getattr(settings, k) for k in ("MODE", "MAX_DAILY_LOSS_PERCENT", "MAX_TRADE_RISK_PERCENT", "MAX_EXPOSURE_PERCENT", "ATR_PERIOD", "ATR_STOP_MULTIPLIER") if hasattr(settings, k)},
    "analysis": [analysis_case() for _ in range(40)],
    "accounts": [risk_case(k) for k in range(60)],
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
statuses = {}
for account in data["accounts"]:
    for step in account["steps"]:
        key = step["risk"]["status"] if not step["error"] else "RECUSADA_PELO_SIMULADOR"
        statuses[key] = statuses.get(key, 0) + 1
print("casos de analise:", len(data["analysis"]), "contas:", len(data["accounts"]), statuses)
