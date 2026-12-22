from core.intelligence.market import MarketIntelligence

analyzer = MarketIntelligence()

prices = [
    100 + (i * 0.5)
    for i in range(30)
]

result = analyzer.analyze(prices)

print("INVEST AI - MARKET INTELLIGENCE")
print("-" * 35)

for key, value in result.items():
    print(f"{key}: {value}")

print("-" * 35)
print("TESTE CONCLUIDO")
