from core.risk.manager import RiskManager

risk = RiskManager(capital=300)

scenarios = [
    ("INICIO DO DIA", 0, 1.5),
    ("PERDA DE 2 REAIS", 2, 1.0),
    ("PERDA DE 2,50 REAIS", 2.5, 0.5),
]

print("=" * 45)
print("INVEST AI - ADVANCED RISK TEST")
print("=" * 45)

for name, loss, expected in scenarios:
    result = risk.evaluate(
        entry=100,
        stop=95,
        daily_loss=loss
    )

    actual = result["perda_potencial"]

    print(f"\n{name}")
    print("Risco permitido:", actual)

    assert abs(actual - expected) < 0.0001

result = risk.evaluate(
    entry=100,
    stop=95,
    daily_loss=3
)

assert result["status"] == "BLOQUEADO"

print("\nLIMITE DIARIO: BLOQUEIO CONFIRMADO")
print("TODOS OS TESTES APROVADOS")
print("EXECUCAO REAL: DESATIVADA")
