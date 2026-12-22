from core.risk.manager import RiskManager

# Capital ficticio exclusivo para testes.
risk = RiskManager(capital=300)

print("=" * 45)
print("INVEST AI - AI RISK MANAGER")
print("=" * 45)

print("\nTESTE 1 - OPERACAO DENTRO DOS LIMITES")

result = risk.evaluate(
    entry=100,
    stop=95,
    daily_loss=0
)

for key, value in result.items():
    print(f"{key}: {value}")

assert result["status"] == "APROVADO_PARA_SIMULACAO"
assert result["perda_potencial"] <= 1.5
assert result["exposicao"] <= 60

print("\nTESTE 2 - LIMITE DIARIO ATINGIDO")

result = risk.evaluate(
    entry=100,
    stop=95,
    daily_loss=3
)

print("Status:", result["status"])
print("Motivo:", result["reason"])

assert result["status"] == "BLOQUEADO"

print("\nTESTE 3 - STOP INVALIDO")

try:
    risk.evaluate(entry=100, stop=100)
    raise AssertionError("O sistema deveria rejeitar o stop.")
except ValueError as error:
    print("Bloqueio correto:", error)

print("\n" + "=" * 45)
print("TODOS OS TESTES CONCLUIDOS")
print("EXECUCAO FINANCEIRA: DESATIVADA")
print("=" * 45)
