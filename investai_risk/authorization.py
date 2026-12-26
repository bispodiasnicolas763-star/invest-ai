"""Fachada de autorizacao sobre o Risk Gate EXISTENTE (nunca o substitui).

Contrato duck-typed (sem isinstance especifico de classe) — compativel
com as tres versoes conhecidas do gate:
  1. main (sem gate): contrato ausente => ValueError explicito;
  2. branch da sessao (arena/70cc7e48): gate completo;
  3. candidato do PR #1 (arena/61dc5f60): mesma superficie publica
     (issue_authorization/verify_authorization/evaluate + engine.
     risk_manager), com correcoes adicionais preservadas.

A fachada DELEGA: mesma instancia de RiskManager, mesma chave HMAC,
mesma transacao. Nao ha segundo gate, nem segunda tabela de nonce.
"""

from dataclasses import dataclass
from math import isfinite
from numbers import Real

from investai_core.errors import ConfigError

# Lados aceitos — espelha o contrato legado (LONG/SHORT preservados)
VALID_SIDES = ("LONG", "SHORT")


@dataclass(frozen=True)
class AuthorizationRequest:
    """Parametros de uma requisicao de autorizacao (validados antes)."""

    asset: str
    side: str
    entry: float
    stop: float
    quantity: float
    ttl_seconds: float = 60.0

    def validate(self) -> None:
        if (not isinstance(self.asset, str) or not self.asset.strip()
                or self.asset != self.asset.strip()):
            raise ValueError("asset invalido")
        if not isinstance(self.side, str) or self.side not in VALID_SIDES:
            raise ValueError(
                f"side invalido: {self.side!r} (aceitos: {VALID_SIDES})"
            )
        for name, value in (
            ("entry", self.entry), ("stop", self.stop),
            ("quantity", self.quantity), ("ttl_seconds", self.ttl_seconds),
        ):
            if isinstance(value, bool) or not isinstance(value, Real):
                raise ValueError(f"{name} deve ser numerico")
            try:
                finite = isfinite(float(value))
            except (OverflowError, TypeError, ValueError):
                finite = False
            if not finite:
                raise ValueError(f"{name} deve ser finito")
        if self.entry <= 0 or self.stop <= 0:
            raise ValueError("entry/stop devem ser > 0")
        if self.quantity <= 0:
            raise ValueError("quantity deve ser > 0")
        if not 0 < self.ttl_seconds <= 600:
            raise ValueError("ttl_seconds deve estar em (0, 600]")
        # coerencia do stop pela direcao (mesma regra do legado)
        if self.side == "LONG" and self.stop >= self.entry:
            raise ValueError(
                "LONG exige stop ABAIXO da entrada"
            )
        if self.side == "SHORT" and self.stop <= self.entry:
            raise ValueError(
                "SHORT exige stop ACIMA da entrada"
            )


class RiskAuthorizationService:
    """Delega autorizacao ao RiskManager legado + pre-flight proprio.

    Pre-flight (camada nova, nao substitui o gate):
    - valida parametros (AuthorizationRequest);
    - opcionalmente verifica limites de PORTFOLIO (PortfolioRiskManager).
    Gate (camada legada, obrigatoria): issue_authorization com avaliacao
    de risco real; execucao somente via engine.open_position(...).
    """

    def __init__(self, engine=None, risk_manager=None,
                 portfolio_manager=None):
        if risk_manager is None and engine is not None:
            risk_manager = getattr(engine, "risk_manager", None)
        if risk_manager is None:
            raise ValueError(
                "informe engine com .risk_manager ou risk_manager "
                "explicito"
            )
        self.engine = engine
        self.risk_manager = risk_manager
        self.portfolio_manager = portfolio_manager
        self._require_contract()

    def _require_contract(self) -> None:
        """Valida a superficie publica esperada (duck-typing)."""
        missing = [
            name
            for name in ("issue_authorization", "verify_authorization",
                         "evaluate")
            if not callable(getattr(self.risk_manager, name, None))
        ]
        if missing:
            raise ValueError(
                "RiskManager sem contrato compativel; faltam: "
                + ", ".join(missing)
                + ". O Risk Gate de simulation/engine.py e obrigatorio."
            )

    # -------------------------------------------------------------- #
    def assert_simulation_only(self) -> None:
        """Guardrail: este servico opera SOMENTE em modo SIMULATION."""
        import os

        from investai_core.config import AppConfig

        AppConfig.load(environ=dict(os.environ))  # levanta se REAL

    def issue(self, request: AuthorizationRequest):
        """Delega a emissao ao RiskManager legado (gate real)."""
        request.validate()
        self.assert_simulation_only()
        if self.portfolio_manager is not None and self.engine is not None:
            # pre-flight considerando a ABERTURA pendente (anti off-by-one)
            self.portfolio_manager.require_no_violations(
                self.engine,
                pending_opens=1,
                pending_notional=request.quantity * request.entry,
                pending_symbol=request.asset,
                pending_risk=request.quantity * abs(request.entry - request.stop),
            )
        return self.risk_manager.issue_authorization(
            request.asset,
            request.side,
            request.entry,
            request.stop,
            request.quantity,
            request.ttl_seconds,
        )

    def verify(self, authorization):
        """Delega a verificacao ao RiskManager legado.

        Retorno: None quando a autorizacao e VALIDA (contrato legado);
        levanta RiskBlockedError/RiskAuthorizationError quando invalida.
        """
        return self.risk_manager.verify_authorization(authorization)

    def evaluate(self, entry, stop, side=None, daily_loss=None) -> dict:
        """Delega a avaliacao de risco ao RiskManager legado."""
        return self.risk_manager.evaluate(
            entry=entry,
            stop=stop,
            daily_loss=daily_loss,
            side=side,
        )

    def authorize_and_open(
        self,
        asset: str,
        side: str,
        quantity: float,
        price: float,
        stop_price: float,
        *,
        ttl_seconds: float = 60.0,
    ):
        """Fluxo completo simulado: pre-flight -> gate -> execucao.

        A execucao e SEMPRE via engine.open_position do legado, que
        revalida o gate dentro da transacao (dupla checagem).
        """
        if self.engine is None:
            raise ValueError(
                "authorize_and_open exige engine (SimulationEngine)"
            )
        open_position = getattr(self.engine, "open_position", None)
        if not callable(open_position):
            raise ValueError("engine sem open_position()")

        request = AuthorizationRequest(
            asset=asset,
            side=side,
            entry=price,
            stop=stop_price,
            quantity=quantity,
            ttl_seconds=ttl_seconds,
        )
        authorization = self.issue(request)
        return open_position(
            asset,
            side,
            quantity,
            price,
            stop_price,
            authorization=authorization,
        )
