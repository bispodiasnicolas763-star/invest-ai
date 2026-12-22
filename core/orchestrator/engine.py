import json
import math
import time
from datetime import datetime, timezone

from core.database import initialize, connect
from config.settings import ATR_PERIOD, ATR_STOP_MULTIPLIER
from core.intelligence.atr import AverageTrueRange
from core.intelligence.market import MarketIntelligence
from core.intelligence.strategy import StrategyLab
from core.decision.engine import DecisionEngine
from core.risk.manager import RiskManager

from markets.data_feed import (
    fetch_candles,
    save_candles,
    initialize_table,
)


class CentralOrchestrator:
    """
    Coordena coleta, análise, decisão e registro.

    Esta versão é exclusivamente analítica.
    Não executa operações financeiras.
    """

    def __init__(
        self,
        assets=None,
        interval="1m",
        candle_limit=120,
        minimum_score=70,
        max_candle_age_seconds=180,
        simulation_engine=None,
        auto_simulate=False,
    ):
        self.assets = assets or ["BTCUSDT", "ETHUSDT", "XRPUSDT"]
        self.interval = interval
        self.candle_limit = candle_limit
        self.max_candle_age_seconds = max_candle_age_seconds

        self.market_analyzer = MarketIntelligence()
        self.strategy_lab = StrategyLab()
        self.decision_engine = DecisionEngine(
            minimum_score=minimum_score
        )

        self.simulation_engine = simulation_engine
        self.auto_simulate = bool(auto_simulate)
        self.risk_manager = None

        if simulation_engine is not None:
            # Reutiliza o RiskManager dono do motor (mesma chave de
            # autorizacao); motores de teste sem risk_manager mantem o
            # comportamento anterior de criacao independente.
            existing_risk_manager = getattr(
                simulation_engine, "risk_manager", None
            )

            if existing_risk_manager is not None:
                self.risk_manager = existing_risk_manager
            else:
                account = simulation_engine.get_account()
                self.risk_manager = RiskManager(
                    capital=account["initial_balance"],
                    simulation_engine=simulation_engine,
                )

        self.interval_ms = {
            "1m": 60_000,
            "3m": 180_000,
            "5m": 300_000,
            "15m": 900_000,
            "30m": 1_800_000,
            "1h": 3_600_000,
            "4h": 14_400_000,
            "1d": 86_400_000,
        }

        if interval not in self.interval_ms:
            raise ValueError("Intervalo ainda não suportado.")

        if candle_limit < 20:
            raise ValueError("São necessários pelo menos 20 candles.")

    def initialize_system(self):
        initialize()
        initialize_table()

    def get_closed_prices(self, asset):
        now_ms = int(time.time() * 1000)
        interval_ms = self.interval_ms[self.interval]

        with connect() as db:
            rows = db.execute(
                """
                SELECT close, open_time
                FROM market_candles
                WHERE asset = ? AND interval = ?
                ORDER BY open_time DESC
                LIMIT ?
                """,
                (asset, self.interval, self.candle_limit),
            ).fetchall()

        closed = [
            row for row in rows
            if int(row[1]) + interval_ms <= now_ms
        ]

        closed.reverse()

        if len(closed) < 20:
            raise ValueError("Dados fechados insuficientes.")

        prices = [float(row[0]) for row in closed]

        if any(
            not math.isfinite(price) or price <= 0
            for price in prices
        ):
            raise ValueError("Preços inválidos nos dados coletados.")

        last_close_time = int(closed[-1][1]) + interval_ms
        age_seconds = (now_ms - last_close_time) / 1000

        if age_seconds > self.max_candle_age_seconds:
            raise ValueError(
                f"Dados desatualizados: {age_seconds:.0f}s."
            )

        return prices, closed[-1][1], age_seconds

    def get_closed_candles(self, asset):
        now_ms = int(time.time() * 1000)
        interval_ms = self.interval_ms[self.interval]

        with connect() as db:
            rows = db.execute(
                """
                SELECT open, high, low, close, open_time
                FROM market_candles
                WHERE asset = ? AND interval = ?
                ORDER BY open_time DESC
                LIMIT ?
                """,
                (asset, self.interval, self.candle_limit),
            ).fetchall()

        closed_rows = [
            row for row in rows
            if int(row[4]) + interval_ms <= now_ms
        ]
        closed_rows.reverse()

        if len(closed_rows) < ATR_PERIOD + 1:
            raise ValueError(
                f"Dados insuficientes para ATR({ATR_PERIOD})."
            )

        candles = [
            {
                "open": float(row[0]),
                "high": float(row[1]),
                "low": float(row[2]),
                "close": float(row[3]),
            }
            for row in closed_rows
        ]

        last_open_time = closed_rows[-1][4]
        last_close_time = int(last_open_time) + interval_ms
        age_seconds = (now_ms - last_close_time) / 1000

        if age_seconds > self.max_candle_age_seconds:
            raise ValueError(
                f"Dados OHLC desatualizados: {age_seconds:.0f}s."
            )

        return candles, last_open_time, age_seconds

    def register_decision(self, asset, decision, analysis):
        reason = {
            "pontuacao": decision["pontuacao"],
            "status": decision["status"],
            "motivos": decision["motivos"],
            "analise": analysis,
            "risk_status": analysis.get(
                "risk_status",
                "NAO_AVALIADO_STOP_NAO_DEFINIDO",
            ),
            "risk_assessment": analysis.get("risk_assessment"),
            "execution": "DISABLED",
        }

        with connect() as db:
            cursor = db.execute(
                """
                INSERT INTO decisions (asset, action, reason)
                VALUES (?, ?, ?)
                """,
                (
                    asset,
                    decision["direcao"],
                    json.dumps(reason, ensure_ascii=False),
                ),
            )

            return cursor.lastrowid

    def analyze_asset(self, asset):
        candles = fetch_candles(
            asset,
            self.interval,
            self.candle_limit,
        )

        saved = save_candles(
            asset,
            candles,
            self.interval,
        )

        prices, last_open_time, age = self.get_closed_prices(asset)
        candles, _, ohlc_age = self.get_closed_candles(asset)

        atr = AverageTrueRange.calculate(
            candles,
            period=ATR_PERIOD,
        )

        market = self.market_analyzer.analyze(prices)
        strategy = self.strategy_lab.evaluate(prices)

        analysis = {
            "preco": market["preco"],
            "rsi": market["rsi"],
            "volatilidade_percentual": (
                market["volatilidade_percentual"]
            ),
            "sinal": strategy["sinal"],
            "regime": strategy["regime"],
        }

        decision = self.decision_engine.evaluate(
            asset,
            analysis,
        )

        if decision["direcao"] == "COMPRA":
            stop_price = AverageTrueRange.stop_price(
                entry=market["preco"],
                side="LONG",
                atr=atr,
                multiplier=ATR_STOP_MULTIPLIER,
            )
            risk_status = "STOP_DEFINIDO_RISCO_NAO_AVALIADO"

        elif decision["direcao"] == "VENDA":
            stop_price = AverageTrueRange.stop_price(
                entry=market["preco"],
                side="SHORT",
                atr=atr,
                multiplier=ATR_STOP_MULTIPLIER,
            )
            risk_status = "STOP_DEFINIDO_RISCO_NAO_AVALIADO"

        else:
            stop_price = None
            risk_status = "NAO_APLICAVEL_SEM_DIRECAO"

        risk_assessment = None
        simulation_result = None
        simulation_status = "NAO_APLICAVEL"
        simulation_error = None
        simulation_opened = False

        if (
            self.risk_manager is not None
            and decision["status"] == "OPORTUNIDADE_PARA_SIMULACAO"
            and stop_price is not None
        ):
            side = (
                "LONG"
                if decision["direcao"] == "COMPRA"
                else "SHORT"
            )

            risk_assessment = self.risk_manager.evaluate(
                entry=market["preco"],
                stop=stop_price,
                side=side,
            )
            risk_status = risk_assessment["status"]

        if (
            risk_assessment is not None
            and risk_assessment.get("status") == "APROVADO_PARA_SIMULACAO"
        ):
            simulation_status = "APROVADA_AGUARDANDO_ABERTURA"

            if self.auto_simulate:
                try:
                    open_positions = self.simulation_engine.list_open_positions()
                    normalized_asset = asset.strip().upper()

                    existing = next(
                        (
                            position for position in open_positions
                            if position["asset"].strip().upper() == normalized_asset
                        ),
                        None,
                    )

                    if existing is not None:
                        simulation_status = "BLOQUEADA_POSICAO_JA_ABERTA"
                        simulation_error = (
                            f"Ja existe uma posicao aberta para {normalized_asset}."
                        )
                    else:
                        authorization = (
                            self.risk_manager.issue_authorization(
                                asset=normalized_asset,
                                side=side,
                                entry=market["preco"],
                                stop=stop_price,
                                quantity=risk_assessment[
                                    "quantidade_calculada"
                                ],
                            )
                        )
                        simulation_result = self.simulation_engine.open_position(
                            asset=normalized_asset,
                            side=side,
                            quantity=authorization.quantity_approved,
                            market_price=market["preco"],
                            stop_price=stop_price,
                            authorization=authorization,
                        )
                        simulation_opened = True
                        simulation_status = "POSICAO_SIMULADA_ABERTA"

                except Exception as error:
                    simulation_status = "BLOQUEADA_NA_ABERTURA"
                    simulation_error = str(error)

        elif risk_assessment is not None:
            simulation_status = "BLOQUEADA_RISCO"

        decision_record = {
            "market": market,
            "strategy": strategy,
            "atr": atr,
            "atr_period": ATR_PERIOD,
            "atr_stop_multiplier": ATR_STOP_MULTIPLIER,
            "stop_inicial": stop_price,
            "risk_status": risk_status,
            "risk_assessment": risk_assessment,
            "simulation_status": simulation_status,
            "simulation_position": simulation_result,
            "simulation_error": simulation_error,
            "execution": "DISABLED",
        }

        record_id = self.register_decision(
            asset,
            decision,
            decision_record,
        )

        return {
            "ativo": asset,
            "preco": market["preco"],
            "regime": strategy["regime"],
            "sinal": strategy["sinal"],
            "rsi": market["rsi"],
            "volatilidade": market["volatilidade_percentual"],
            "atr": atr,
            "atr_period": ATR_PERIOD,
            "atr_stop_multiplier": ATR_STOP_MULTIPLIER,
            "stop_inicial": stop_price,
            "idade_ohlc_segundos": round(ohlc_age, 1),
            "pontuacao": decision["pontuacao"],
            "direcao": decision["direcao"],
            "status": decision["status"],
            "registro_id": record_id,
            "candles_novos": saved,
            "idade_dados_segundos": round(age, 1),
            "risk_status": risk_status,
            "risk_assessment": risk_assessment,
            "elegivel_para_simulacao": simulation_opened,
            "simulation_status": simulation_status,
            "simulation_position": simulation_result,
            "simulation_error": simulation_error,
            "execution": "DISABLED",
        }


    def monitor_simulated_stops(self, market_prices):
        """Aciona os stops usando preços atuais fornecidos pelo chamador."""
        if self.simulation_engine is None:
            raise RuntimeError("Simulador não configurado.")

        if not isinstance(market_prices, dict) or not market_prices:
            raise ValueError("Informe um dicionário de preços atuais.")

        result = self.simulation_engine.monitor_stops(market_prices)
        result["execution"] = "DISABLED"
        return result

    def run_once(self):
        self.initialize_system()

        report = {
            "sistema": "INVEST AI",
            "modo": "SIMULATION",
            "inicio_utc": datetime.now(timezone.utc).isoformat(),
            "execucao_real": "DISABLED",
            "resultados": [],
            "erros": [],
        }

        for asset in self.assets:
            try:
                result = self.analyze_asset(asset)
                report["resultados"].append(result)

            except Exception as error:
                report["erros"].append({
                    "ativo": asset,
                    "erro": str(error),
                })

        report["fim_utc"] = datetime.now(timezone.utc).isoformat()

        return report

    def print_report(self, report):
        print("=" * 50)
        print("INVEST AI - CENTRAL ORCHESTRATOR")
        print("Modo:", report["modo"])
        print("Execução real:", report["execucao_real"])
        print("=" * 50)

        for item in report["resultados"]:
            print()
            print("ATIVO:", item["ativo"])
            print("Preço:", item["preco"])
            print("Regime:", item["regime"])
            print("Sinal:", item["sinal"])
            print("RSI:", item["rsi"])
            print("ATR:", item["atr"])
            print("Stop inicial:", item["stop_inicial"])
            print("Pontuação:", item["pontuacao"])
            print("Decisão:", item["direcao"])
            print("Status:", item["status"])
            print("Registro SQLite:", item["registro_id"])
            print("Risco:", item["risk_status"])
            print("Elegível para simulação:",
                  item["elegivel_para_simulacao"])

        for error in report["erros"]:
            print()
            print("ERRO:", error["ativo"], "-", error["erro"])

        print()
        print("VARREDURA CONCLUÍDA")
        print("Execução financeira: DESATIVADA")
        print("=" * 50)
