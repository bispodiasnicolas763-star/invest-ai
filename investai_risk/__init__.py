"""INVEST AI RISK — gestao de risco sobre o Risk Gate existente.

Pacote 4 de 5 da arquitetura modular do INVEST AI.

Este pacote NAO substitui nem duplica o Risk Gate implementado em
`core/risk/manager.py` + `simulation/engine.py` (legado). Ele:

- EXPÕE uma fachada (RiskAuthorizationService) que DELEGA para o
  RiskManager/SimulationEngine existentes — mesma instancia, mesma
  chave HMAC, mesma transacao (duck-typed: funciona com a versao da
  main, da branch da sessao e com o candidato do PR #1);
- ADICIONA capacidades novas que o legado nao tem: exposicao
  agregada legivel, portfolio-level (max posicoes/concentracao),
  dimensionamento (ATR/Kelly) e auditoria com cadeia de hash;
- NUNCA altera limites de risco, NUNCA autoriza operacoes reais e
  NUNCA grava em registros financeiros.

O gate obrigatorio de aberturas SIMULADAS permanece em
`simulation/engine.py::open_position` — este pacote apenas o usa.
"""

from investai_risk.audit import RiskAuditLog
from investai_risk.advisory import PortfolioRiskAdvisory, SimulationRiskRequestBuilder
from investai_risk.authorization import RiskAuthorizationService
from investai_risk.exposure import ExposureCalculator, ExposureReport
from investai_risk.portfolio import (
    PortfolioLimits,
    PortfolioRiskManager,
    PortfolioRiskReport,
)
from investai_risk.stress import PortfolioStressTester, StressReport, StressResult
from investai_risk.sizing import (
    atr_position_size,
    kelly_fraction,
    kelly_position_size,
    volatility_position_size,
)

__all__ = [
    "ExposureCalculator",
    "ExposureReport",
    "PortfolioLimits",
    "PortfolioRiskManager",
    "PortfolioRiskAdvisory",
    "SimulationRiskRequestBuilder",
    "PortfolioRiskReport",
    "PortfolioStressTester",
    "StressReport",
    "StressResult",
    "RiskAuditLog",
    "RiskAuthorizationService",
    "atr_position_size",
    "kelly_fraction",
    "kelly_position_size",
    "volatility_position_size",
]
