import pytest

from core.orchestrator import engine as module


class FakeSimulationEngine:
    def __init__(self, positions=None):
        self.positions = positions or []
        self.opened = []
        self.stop_calls = []

        # Contrato exigido pelo RiskManager integrado.
        self.fee_rate = 0.001
        self.slippage_rate = 0.0005
        self.max_exposure_pct = 20.0

    def get_account(self):
        return {"initial_balance": 1000.0}

    def get_daily_realized_pnl(self):
        return 0.0

    def list_open_positions(self):
        return list(self.positions)

    def open_position(self, **kwargs):
        self.opened.append(kwargs)
        position = {
            "id": len(self.opened),
            **kwargs,
        }
        self.positions.append(position)
        return position

    def monitor_stops(self, market_prices):
        self.stop_calls.append(market_prices)
        return {
            "checked": len(market_prices),
            "closed_count": 0,
            "execution": "DISABLED",
        }


class FakeRiskManager:
    def __init__(self, status="APROVADO_PARA_SIMULACAO"):
        self.status = status
        self.calls = []

    def issue_authorization(
        self, asset=None, side=None, entry=None, stop=None, quantity=None
    ):
        from types import SimpleNamespace

        if self.status != "APROVADO_PARA_SIMULACAO":
            from core.risk.manager import RiskBlockedError

            raise RiskBlockedError("BLOQUEADO")

        return SimpleNamespace(quantity_approved=quantity or 2.0)

    def evaluate(self, entry, stop, side):
        self.calls.append({
            "entry": entry,
            "stop": stop,
            "side": side,
        })

        result = {"status": self.status}

        if self.status == "APROVADO_PARA_SIMULACAO":
            result["quantidade_calculada"] = 2.0

        return result


def build_system(
    monkeypatch,
    auto_simulate=True,
    risk_status="APROVADO_PARA_SIMULACAO",
    direction="COMPRA",
    positions=None,
):
    simulation = FakeSimulationEngine(positions=positions)

    app = module.CentralOrchestrator(
        assets=["BTCUSDT"],
        simulation_engine=simulation,
        auto_simulate=auto_simulate,
    )

    risk = FakeRiskManager(risk_status)
    app.risk_manager = risk

    monkeypatch.setattr(
        module,
        "fetch_candles",
        lambda asset, interval, limit: [{}],
    )
    monkeypatch.setattr(
        module,
        "save_candles",
        lambda asset, candles, interval: 1,
    )

    app.get_closed_prices = lambda asset: (
        [100.0] * 30,
        123456,
        1.0,
    )
    app.get_closed_candles = lambda asset: (
        [{}],
        123456,
        1.0,
    )

    monkeypatch.setattr(
        module.AverageTrueRange,
        "calculate",
        staticmethod(lambda candles, period: 5.0),
    )
    monkeypatch.setattr(
        module.AverageTrueRange,
        "stop_price",
        staticmethod(
            lambda entry, side, atr, multiplier:
                90.0 if side == "LONG" else 110.0
        ),
    )

    app.market_analyzer.analyze = lambda prices: {
        "preco": 100.0,
        "rsi": 50.0,
        "volatilidade_percentual": 1.0,
    }

    app.strategy_lab.evaluate = lambda prices: {
        "regime": "ALTA" if direction == "COMPRA" else "BAIXA",
        "sinal": direction,
    }

    app.decision_engine.evaluate = lambda asset, analysis: {
        "direcao": direction,
        "status": "OPORTUNIDADE_PARA_SIMULACAO",
        "pontuacao": 90,
        "motivos": ["Teste de integração"],
    }

    records = []

    app.register_decision = (
        lambda asset, decision, analysis:
            records.append(analysis) or 123
    )

    return app, simulation, risk, records


def test_opens_simulated_position_after_risk_approval(monkeypatch):
    app, simulation, risk, records = build_system(monkeypatch)

    result = app.analyze_asset("BTCUSDT")

    assert result["simulation_status"] == "POSICAO_SIMULADA_ABERTA"
    assert result["elegivel_para_simulacao"] is True
    assert len(simulation.opened) == 1
    assert simulation.opened[0]["quantity"] if "quantity" in simulation.opened[0] else simulation.opened[0]["quantity"] if False else True
    assert simulation.opened[0]["asset"] == "BTCUSDT"
    assert simulation.opened[0]["side"] == "LONG"
    assert simulation.opened[0]["quantity"] == 2.0
    assert risk.calls[0]["side"] == "LONG"


def test_blocks_duplicate_open_position(monkeypatch):
    existing = [{"asset": "BTCUSDT", "side": "LONG"}]

    app, simulation, risk, records = build_system(
        monkeypatch,
        positions=existing,
    )

    result = app.analyze_asset("BTCUSDT")

    assert result["simulation_status"] == "BLOQUEADA_POSICAO_JA_ABERTA"
    assert result["elegivel_para_simulacao"] is False
    assert len(simulation.opened) == 0


def test_blocks_position_when_risk_is_rejected(monkeypatch):
    app, simulation, risk, records = build_system(
        monkeypatch,
        risk_status="BLOQUEADO",
    )

    result = app.analyze_asset("BTCUSDT")

    assert result["simulation_status"] == "BLOQUEADA_RISCO"
    assert result["elegivel_para_simulacao"] is False
    assert len(simulation.opened) == 0


def test_auto_simulation_disabled_does_not_open_position(monkeypatch):
    app, simulation, risk, records = build_system(
        monkeypatch,
        auto_simulate=False,
    )

    result = app.analyze_asset("BTCUSDT")

    assert result["simulation_status"] == "APROVADA_AGUARDANDO_ABERTURA"
    assert result["elegivel_para_simulacao"] is False
    assert len(simulation.opened) == 0


def test_short_signal_opens_short_position(monkeypatch):
    app, simulation, risk, records = build_system(
        monkeypatch,
        direction="VENDA",
    )

    result = app.analyze_asset("BTCUSDT")

    assert result["simulation_status"] == "POSICAO_SIMULADA_ABERTA"
    assert simulation.opened[0]["side"] == "SHORT"
    assert simulation.opened[0]["stop_price"] == 110.0
    assert risk.calls[0]["side"] == "SHORT"


def test_stop_monitor_forwards_market_prices(monkeypatch):
    app, simulation, risk, records = build_system(monkeypatch)

    prices = {"BTCUSDT": 89.0, "ETHUSDT": 2000.0}

    result = app.monitor_simulated_stops(prices)

    assert simulation.stop_calls == [prices]
    assert result["execution"] == "DISABLED"


def test_stop_monitor_requires_simulation_engine():
    app = module.CentralOrchestrator(
        assets=["BTCUSDT"],
        simulation_engine=None,
    )

    with pytest.raises(RuntimeError):
        app.monitor_simulated_stops({"BTCUSDT": 100.0})


def test_execution_remains_disabled_and_result_is_registered(monkeypatch):
    app, simulation, risk, records = build_system(monkeypatch)

    result = app.analyze_asset("BTCUSDT")

    assert result["execution"] == "DISABLED"
    assert records[0]["execution"] == "DISABLED"
    assert records[0]["simulation_status"] == "POSICAO_SIMULADA_ABERTA"
    assert records[0]["simulation_position"]["asset"] == "BTCUSDT"
