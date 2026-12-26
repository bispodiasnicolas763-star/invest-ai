from config.settings import (
    MAX_TRADE_RISK_PERCENT,
    MAX_DAILY_LOSS_PERCENT,
    MAX_EXPOSURE_PERCENT,
)
from dataclasses import dataclass, replace
from math import isfinite
import hashlib
import hmac
import json
import re
import secrets
import time


AUTHORIZATION_TTL_SECONDS = 60.0
AUTHORIZATION_MAX_TTL_SECONDS = 600.0


class RiskBlockedError(Exception):
    """O RiskManager recusou emitir uma autorizacao de abertura."""


@dataclass(frozen=True)
class RiskAuthorization:
    """Autorizacao de ABERTURA emitida pelo RiskManager.

    Protecoes combinadas (nenhuma isolada e infalsificavel em-processo):
    HMAC-SHA256 com chave secreta por instancia, correspondencia exata
    com a operacao (conta, ativo, lado, quantidade, preco, stop e
    parametros de risco/custos), nonce de uso unico persistido em
    SQLite, validade temporal e revalidacao do risco no momento da
    abertura. Ver RELATORIO_RISK_GATE.md (limitacoes conhecidas).
    """

    version: int
    nonce: str
    account_name: str
    asset: str
    side: str
    quantity_approved: float
    entry_ref: float
    stop: float
    trade_risk_pct: float
    daily_loss_pct: float
    max_exposure_pct: float
    fee_rate: float
    slippage_rate: float
    capital: float
    issued_at: float
    expires_at: float
    signature: str


class RiskManager:

    @staticmethod
    def _number(value, name):
        if isinstance(value, bool):
            raise ValueError(f"{name} deve ser numerico.")

        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"{name} deve ser numerico.")

        if not isfinite(number):
            raise ValueError(f"{name} deve ser finito.")

        return number

    def __init__(
        self,
        capital,
        trade_risk_pct=MAX_TRADE_RISK_PERCENT,
        daily_loss_pct=MAX_DAILY_LOSS_PERCENT,
        max_exposure_pct=MAX_EXPOSURE_PERCENT,
        simulation_engine=None,
    ):
        capital = self._number(capital, "Capital")
        trade_risk_pct = self._number(
            trade_risk_pct, "Risco por operacao"
        )
        daily_loss_pct = self._number(
            daily_loss_pct, "Limite diario"
        )
        max_exposure_pct = self._number(
            max_exposure_pct, "Exposicao"
        )

        if capital <= 0:
            raise ValueError("Capital deve ser positivo.")

        if not 0 < trade_risk_pct <= 100:
            raise ValueError("Percentual de risco invalido.")

        if not 0 < daily_loss_pct <= 100:
            raise ValueError("Limite diario invalido.")

        if not 0 < max_exposure_pct <= 100:
            raise ValueError("Exposicao invalida.")

        if simulation_engine is not None:
            required = (
                "get_account",
                "get_daily_realized_pnl",
                "fee_rate",
                "slippage_rate",
                "max_exposure_pct",
            )
            if any(not hasattr(simulation_engine, name) for name in required):
                raise ValueError("SimulationEngine incompativel.")

            account = simulation_engine.get_account()
            engine_capital = self._number(
                account["initial_balance"], "Capital do simulador"
            )

            if abs(capital - engine_capital) > 1e-8:
                raise ValueError(
                    "Capital deve corresponder ao capital inicial "
                    "da conta de simulacao."
                )

            engine_exposure = self._number(
                simulation_engine.max_exposure_pct,
                "Exposicao do simulador",
            )
            if not 0 < engine_exposure <= 100:
                raise ValueError(
                    "Exposicao do simulador invalida."
                )

            max_exposure_pct = min(
                max_exposure_pct,
                engine_exposure,
            )

        self.capital = capital
        self.trade_risk_pct = trade_risk_pct
        self.daily_loss_pct = daily_loss_pct
        self.max_exposure_pct = max_exposure_pct
        self.simulation_engine = simulation_engine

        # Chave de assinatura das autorizacoes: secreta por instancia,
        # nunca exposta por API publica. Em conjunto com nonce de uso
        # unico e revalidacao no motor, eleva o custo de contornar o
        # gate por chamada direta (ver limitacoes no relatorio).
        self._authorization_key = secrets.token_bytes(32)

    @staticmethod
    def _blocked(reason, **details):
        result = {
            "status": "BLOQUEADO",
            "reason": reason,
            "execution": "DISABLED",
        }
        result.update(details)
        return result

    def evaluate(self, entry, stop, daily_loss=None, side=None):
        entry = self._number(entry, "Preco de entrada")
        stop = self._number(stop, "Stop")

        if entry <= 0 or stop <= 0:
            raise ValueError("Precos devem ser positivos.")

        if entry == stop:
            raise ValueError("Stop deve ser diferente da entrada.")

        normalized_side = None
        if side is not None:
            normalized_side = str(side).strip().upper()
            if normalized_side not in ("LONG", "SHORT"):
                raise ValueError("Lado deve ser LONG ou SHORT.")

            if normalized_side == "LONG" and stop >= entry:
                raise ValueError("Stop LONG deve ficar abaixo da entrada.")

            if normalized_side == "SHORT" and stop <= entry:
                raise ValueError("Stop SHORT deve ficar acima da entrada.")

        engine = self.simulation_engine

        if engine is None:
            daily_loss = 0.0 if daily_loss is None else self._number(
                daily_loss, "Perda diaria"
            )

            if daily_loss < 0:
                raise ValueError("Perda diaria invalida.")

            daily_limit = self.capital * self.daily_loss_pct / 100
            remaining_daily = daily_limit - daily_loss

            if remaining_daily <= 0:
                return self._blocked(
                    "LIMITE_DIARIO_ATINGIDO",
                    limite_diario=round(daily_limit, 4),
                    perda_acumulada=round(daily_loss, 4),
                    execution="DISABLED",
                )

            risk_limit = self.capital * self.trade_risk_pct / 100
            effective_risk = min(risk_limit, remaining_daily)
            exposure_limit = self.capital * self.max_exposure_pct / 100

            distance = abs(entry - stop)
            quantity_by_risk = effective_risk / distance
            quantity_by_exposure = exposure_limit / entry
            quantity = min(quantity_by_risk, quantity_by_exposure)

            notional = quantity * entry
            potential_loss = quantity * distance

            return {
                "status": "APROVADO_PARA_SIMULACAO",
                "capital": round(self.capital, 2),
                "risco_original": round(risk_limit, 4),
                "risco_efetivo": round(effective_risk, 4),
                "limite_diario": round(daily_limit, 4),
                "perda_acumulada": round(daily_loss, 4),
                "perda_diaria_restante": round(remaining_daily, 4),
                "quantidade_calculada": round(quantity, 8),
                "exposicao": round(notional, 4),
                "perda_potencial": round(potential_loss, 4),
                "execution": "DISABLED",
            }

        if normalized_side is None:
            raise ValueError(
                "Lado LONG ou SHORT obrigatorio na integracao."
            )

        account = engine.get_account()

        # A perda diaria vem do historico persistido da propria conta.
        daily_net_pnl = self._number(
            engine.get_daily_realized_pnl(),
            "PnL diario"
        )
        accumulated_loss = max(0.0, -daily_net_pnl)

        daily_limit = self.capital * self.daily_loss_pct / 100
        remaining_daily = daily_limit - accumulated_loss

        if remaining_daily <= 1e-12:
            return self._blocked(
                "LIMITE_DIARIO_ATINGIDO",
                limite_diario=round(daily_limit, 4),
                perda_acumulada=round(accumulated_loss, 4),
                pnl_realizado_diario=round(daily_net_pnl, 4),
            )

        risk_limit = self.capital * self.trade_risk_pct / 100
        effective_risk = min(risk_limit, remaining_daily)

        fee_rate = self._number(engine.fee_rate, "Taxa")
        slippage = self._number(engine.slippage_rate, "Slippage")

        if not 0 <= fee_rate < 1 or not 0 <= slippage < 1:
            raise ValueError("Custos do simulador invalidos.")

        # Precos estimados com slippage adverso nos dois lados.
        if normalized_side == "LONG":
            entry_execution = entry * (1 + slippage)
            stop_execution = stop * (1 - slippage)
            gross_loss_per_unit = entry_execution - stop_execution
        else:
            entry_execution = entry * (1 - slippage)
            stop_execution = stop * (1 + slippage)
            gross_loss_per_unit = stop_execution - entry_execution

        entry_fee_per_unit = entry_execution * fee_rate
        exit_fee_per_unit = stop_execution * fee_rate

        loss_per_unit = (
            gross_loss_per_unit
            + entry_fee_per_unit
            + exit_fee_per_unit
        )

        if not isfinite(loss_per_unit) or loss_per_unit <= 0:
            raise ValueError("Perda estimada por unidade invalida.")

        account_capital = self._number(
            account["initial_balance"], "Capital da conta"
        )
        cash_balance = self._number(
            account["cash_balance"], "Saldo disponivel"
        )
        reserved_exposure = self._number(
            account["reserved_exposure"], "Exposicao atual"
        )

        exposure_limit = (
            account_capital * self.max_exposure_pct / 100
        )
        remaining_exposure = max(
            0.0, exposure_limit - reserved_exposure
        )

        if remaining_exposure <= 1e-12:
            return self._blocked(
                "LIMITE_DE_EXPOSICAO_ATINGIDO",
                exposicao_atual=round(reserved_exposure, 4),
                limite_exposicao=round(exposure_limit, 4),
            )

        if cash_balance <= 0:
            return self._blocked("SALDO_DISPONIVEL_INSUFICIENTE")

        quantity_by_risk = effective_risk / loss_per_unit
        quantity_by_exposure = remaining_exposure / entry_execution
        quantity_by_cash = cash_balance / (
            entry_execution * (1 + fee_rate)
        )

        quantity = min(
            quantity_by_risk,
            quantity_by_exposure,
            quantity_by_cash,
        )

        if not isfinite(quantity) or quantity <= 0:
            return self._blocked("QUANTIDADE_INSUFICIENTE")

        notional = quantity * entry_execution
        potential_loss = quantity * loss_per_unit
        estimated_costs = quantity * (
            entry_fee_per_unit + exit_fee_per_unit
        )

        return {
            "status": "APROVADO_PARA_SIMULACAO",
            "capital": round(self.capital, 2),
            "side": normalized_side,
            "risco_original": round(risk_limit, 4),
            "risco_efetivo": round(effective_risk, 4),
            "limite_diario": round(daily_limit, 4),
            "perda_acumulada": round(accumulated_loss, 4),
            "pnl_realizado_diario": round(daily_net_pnl, 4),
            "perda_diaria_restante": round(remaining_daily, 4),
            "preco_entrada_estimado": round(entry_execution, 8),
            "preco_stop_estimado": round(stop_execution, 8),
            "perda_por_unidade": round(loss_per_unit, 8),
            "custos_estimados": round(estimated_costs, 8),
            "quantidade_calculada": round(quantity, 8),
            "exposicao": round(notional, 4),
            "exposicao_atual": round(reserved_exposure, 4),
            "exposicao_restante": round(remaining_exposure, 4),
            "saldo_disponivel": round(cash_balance, 4),
            "perda_potencial": round(potential_loss, 4),
            "execution": "DISABLED",
        }

    def _authorization_payload(self, authorization):
        """Campos assinados de uma autorizacao (exclui a assinatura)."""
        return {
            "version": authorization.version,
            "nonce": authorization.nonce,
            "account_name": authorization.account_name,
            "asset": authorization.asset,
            "side": authorization.side,
            "quantity_approved": authorization.quantity_approved,
            "entry_ref": authorization.entry_ref,
            "stop": authorization.stop,
            "trade_risk_pct": authorization.trade_risk_pct,
            "daily_loss_pct": authorization.daily_loss_pct,
            "max_exposure_pct": authorization.max_exposure_pct,
            "fee_rate": authorization.fee_rate,
            "slippage_rate": authorization.slippage_rate,
            "capital": authorization.capital,
            "issued_at": authorization.issued_at,
            "expires_at": authorization.expires_at,
        }

    def _sign_authorization(self, payload):
        message = json.dumps(
            payload, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        return hmac.new(
            self._authorization_key, message, hashlib.sha256
        ).hexdigest()

    def issue_authorization(
        self,
        asset,
        side,
        entry,
        stop,
        quantity=None,
        ttl_seconds=AUTHORIZATION_TTL_SECONDS,
    ):
        """Emite uma autorizacao de uso unico para uma abertura exata.

        Reavalia o risco com o estado ATUAL da conta antes de assinar.
        Se a quantidade pretendida exceder o maximo aprovado, a
        autorizacao e emitida com o maximo; o SimulationEngine recusa
        qualquer quantidade acima do valor autorizado.
        """
        if self.simulation_engine is None:
            raise ValueError(
                "Autorizacao exige integracao com o SimulationEngine."
            )

        asset = str(asset).strip().upper()
        if not asset:
            raise ValueError("Ativo obrigatorio.")

        ttl = self._number(ttl_seconds, "Validade da autorizacao")
        if not 0 <= ttl <= AUTHORIZATION_MAX_TTL_SECONDS:
            raise ValueError("Validade da autorizacao invalida.")

        if quantity is not None:
            quantity = self._number(quantity, "Quantidade pretendida")
            if quantity <= 0:
                raise ValueError(
                    "Quantidade pretendida deve ser positiva."
                )

        assessment = self.evaluate(entry=entry, stop=stop, side=side)

        if assessment.get("status") != "APROVADO_PARA_SIMULACAO":
            raise RiskBlockedError(
                assessment.get("reason", "RISCO_BLOQUEADO")
            )

        max_quantity = self._number(
            assessment["quantidade_calculada"],
            "Quantidade aprovada",
        )

        approved = (
            max_quantity
            if quantity is None
            else min(quantity, max_quantity)
        )

        if not isfinite(approved) or approved <= 0:
            raise RiskBlockedError("QUANTIDADE_INSUFICIENTE")

        now = time.time()
        account_name = str(
            getattr(self.simulation_engine, "account_name", "")
        )

        unsigned = RiskAuthorization(
            version=1,
            nonce=secrets.token_hex(16),
            account_name=account_name,
            asset=asset,
            side=str(side).strip().upper(),
            quantity_approved=approved,
            entry_ref=self._number(entry, "Entrada"),
            stop=self._number(stop, "Stop"),
            trade_risk_pct=self.trade_risk_pct,
            daily_loss_pct=self.daily_loss_pct,
            max_exposure_pct=self.max_exposure_pct,
            fee_rate=self._number(
                self.simulation_engine.fee_rate, "Taxa"
            ),
            slippage_rate=self._number(
                self.simulation_engine.slippage_rate, "Slippage"
            ),
            capital=self.capital,
            issued_at=now,
            expires_at=now + ttl,
            signature="",
        )

        signature = self._sign_authorization(
            self._authorization_payload(unsigned)
        )

        return replace(unsigned, signature=signature)

    def _validate_authorization_fields(self, authorization):
        """Valida tipos, dominios e coerencia antes de serializar dados externos."""
        if type(authorization.version) is not int or authorization.version != 1:
            raise RiskBlockedError("VERSAO_INVALIDA")

        for field in ("account_name", "asset", "side", "nonce", "signature"):
            value = getattr(authorization, field, None)
            if not isinstance(value, str) or not value or value != value.strip():
                raise RiskBlockedError("AUTORIZACAO_MALFORMADA")

        if authorization.asset != authorization.asset.upper():
            raise RiskBlockedError("AUTORIZACAO_MALFORMADA")
        if authorization.side not in ("LONG", "SHORT"):
            raise RiskBlockedError("AUTORIZACAO_MALFORMADA")
        if re.fullmatch(r"[0-9a-f]{32}", authorization.nonce) is None:
            raise RiskBlockedError("AUTORIZACAO_MALFORMADA")
        if re.fullmatch(r"[0-9a-f]{64}", authorization.signature) is None:
            raise RiskBlockedError("AUTORIZACAO_MALFORMADA")

        numeric_fields = (
            "quantity_approved", "entry_ref", "stop", "trade_risk_pct",
            "daily_loss_pct", "max_exposure_pct", "fee_rate",
            "slippage_rate", "capital", "issued_at", "expires_at",
        )
        values = {}
        for field in numeric_fields:
            value = getattr(authorization, field, None)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise RiskBlockedError("AUTORIZACAO_MALFORMADA")
            try:
                number = float(value)
            except (TypeError, ValueError, OverflowError):
                raise RiskBlockedError("AUTORIZACAO_MALFORMADA") from None
            if not isfinite(number):
                raise RiskBlockedError("AUTORIZACAO_MALFORMADA")
            values[field] = number

        if any(values[name] <= 0 for name in (
            "quantity_approved", "entry_ref", "stop", "capital"
        )):
            raise RiskBlockedError("AUTORIZACAO_MALFORMADA")
        if values["issued_at"] < 0 or values["expires_at"] < values["issued_at"]:
            raise RiskBlockedError("AUTORIZACAO_MALFORMADA")

        for field in ("trade_risk_pct", "daily_loss_pct", "max_exposure_pct"):
            if not 0 < values[field] <= 100:
                raise RiskBlockedError("AUTORIZACAO_MALFORMADA")
        for field in ("fee_rate", "slippage_rate"):
            if not 0 <= values[field] < 1:
                raise RiskBlockedError("AUTORIZACAO_MALFORMADA")

        if authorization.side == "LONG" and values["stop"] >= values["entry_ref"]:
            raise RiskBlockedError("AUTORIZACAO_MALFORMADA")
        if authorization.side == "SHORT" and values["stop"] <= values["entry_ref"]:
            raise RiskBlockedError("AUTORIZACAO_MALFORMADA")

        ttl = values["expires_at"] - values["issued_at"]
        if ttl > AUTHORIZATION_MAX_TTL_SECONDS:
            raise RiskBlockedError("AUTORIZACAO_MALFORMADA")
        now = time.time()
        if values["issued_at"] > now + 5.0:
            raise RiskBlockedError("AUTORIZACAO_MALFORMADA")
        if now >= values["expires_at"]:
            raise RiskBlockedError("AUTORIZACAO_EXPIRADA")

    def verify_authorization(self, authorization):
        """Valida estrutura, HMAC e validade temporal em modo fail-closed."""
        if not isinstance(authorization, RiskAuthorization):
            raise RiskBlockedError("AUTORIZACAO_INVALIDA")

        self._validate_authorization_fields(authorization)
        try:
            expected = self._sign_authorization(
                self._authorization_payload(authorization)
            )
        except (TypeError, ValueError, OverflowError, AttributeError):
            raise RiskBlockedError("AUTORIZACAO_MALFORMADA") from None

        if not hmac.compare_digest(expected, authorization.signature):
            raise RiskBlockedError("ASSINATURA_INVALIDA")
