import math
from core.intelligence.strategy import StrategyLab

lab = StrategyLab()

scenarios = {
    "MERCADO EM ALTA": [
        100 + i * 0.25 + 1.5 * math.sin(i * math.pi / 2)
        for i in range(40)
    ],

    "MERCADO EM BAIXA": [
        150 - i * 0.25 + 1.5 * math.sin(i * math.pi / 2)
        for i in range(40)
    ],

    "MERCADO LATERAL": [
        100 + 1.5 * math.sin(i * math.pi / 2)
        for i in range(40)
    ]
}

print("=" * 42)
print("INVEST AI - STRATEGY LAB")
print("=" * 42)

for name, prices in scenarios.items():
    result = lab.evaluate(prices)

    print("\n" + name)
    print("-" * 35)

    for key, value in result.items():
        print(f"{key}: {value}")

print("\n" + "=" * 42)
print("LABORATORIO CONCLUIDO")
print("Execucao real: DESATIVADA")
print("=" * 42)
