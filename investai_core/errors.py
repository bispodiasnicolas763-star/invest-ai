"""Hierarquia de erros do INVEST AI CORE.

Todos os erros de pacotes novos derivam de InvestCoreError, permitindo
tratamento unico por camada. Os erros legados (SimulationError,
RiskBlockedError, ValueError de validacao) permanecem em seus modulos
originais e nao sao substituidos — ver REPORT.md (integracao).
"""


class InvestCoreError(Exception):
    """Base de todos os erros do INVEST AI CORE."""


class ConfigError(InvestCoreError):
    """Configuracao invalida ou tentativa de alterar modo de execucao."""


class StorageError(InvestCoreError):
    """Falha de armazenamento ou migracao inconsistente."""


class ContractError(InvestCoreError):
    """Violacao de contrato entre modulos (dados ou interfaces)."""


class DataError(InvestCoreError):
    """Erro generico de dados de mercado."""


class ProviderError(DataError):
    """Falha de provedor de dados (rede, resposta invalida, timeout)."""


class ValidationError(DataError):
    """Dados de mercado rejeitados pela validacao de qualidade."""


class BrainError(InvestCoreError):
    """Erro do pacote INVEST AI BRAIN."""


class GuardrailError(BrainError):
    """Violacao de guardrail de seguranca do BRAIN (IA advisory-only)."""
