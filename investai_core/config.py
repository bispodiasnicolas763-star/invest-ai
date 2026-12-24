"""Configuracao central do INVEST AI (ambiente + politicas imutaveis).

Regras de seguranca (invariantes):
1. Modo de execucao aceito APENAS "SIMULATION" — tentar carregar
   INVEST_AI_MODE=REAL (ou qualquer outro) levanta ConfigError. A
   execucao financeira real esta permanentemente desativada nesta fase.
2. Limites de risco (diario, por operacao, exposicao) e parametros ATR
   sao lidos EXCLUSIVAMENTE de config.settings e nao podem ser
   sobrescritos por ambiente — nenhuma variavel de ambiente altera risco.
3. Nenhuma credencial e suportada por este modulo.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from config.settings import (
    APP_NAME,
    ATR_PERIOD,
    ATR_STOP_MULTIPLIER,
    DATABASE_PATH,
    MAX_DAILY_LOSS_PERCENT,
    MAX_EXPOSURE_PERCENT,
    MAX_TRADE_RISK_PERCENT,
    MODE,
    VERSION,
)
from investai_core.errors import ConfigError

_ALLOWED_MODES = frozenset({"SIMULATION"})
_ALLOWED_LOG_LEVELS = frozenset(
    {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
)


@dataclass(frozen=True)
class AppConfig:
    """Configuracao imutavel carregada do ambiente + config.settings."""

    app_name: str
    version: str
    mode: str
    home: Path
    log_level: str
    database_path: Path
    max_daily_loss_percent: float
    max_trade_risk_percent: float
    max_exposure_percent: float
    atr_period: int
    atr_stop_multiplier: float

    @classmethod
    def load(cls, environ=None) -> "AppConfig":
        env = os.environ if environ is None else environ

        mode = str(env.get("INVEST_AI_MODE", MODE)).strip().upper()
        if mode not in _ALLOWED_MODES:
            raise ConfigError(
                f"Modo {mode!r} invalido: a execucao financeira real "
                "esta permanentemente desativada. "
                f"Modos permitidos: {sorted(_ALLOWED_MODES)}."
            )

        log_level = str(
            env.get("INVEST_AI_LOG_LEVEL", "INFO")
        ).strip().upper()
        if log_level not in _ALLOWED_LOG_LEVELS:
            raise ConfigError(
                f"INVEST_AI_LOG_LEVEL invalido: {log_level!r}. "
                f"Validos: {sorted(_ALLOWED_LOG_LEVELS)}"
            )

        home = Path(str(env.get("INVEST_AI_HOME", "memory")))

        return cls(
            app_name=APP_NAME,
            version=VERSION,
            mode=mode,
            home=home,
            log_level=log_level,
            # O arquivo do banco acompanha o home; nome preservado.
            database_path=home / Path(DATABASE_PATH).name,
            max_daily_loss_percent=float(MAX_DAILY_LOSS_PERCENT),
            max_trade_risk_percent=float(MAX_TRADE_RISK_PERCENT),
            max_exposure_percent=float(MAX_EXPOSURE_PERCENT),
            atr_period=int(ATR_PERIOD),
            atr_stop_multiplier=float(ATR_STOP_MULTIPLIER),
        )

    def resolve(self, name: str) -> Path:
        """Resolve um arquivo dentro do home da aplicacao."""
        return self.home / name
