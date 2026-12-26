import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone

from core.intelligence.strategy import StrategyLab
from markets.data_feed import (
    fetch_candles,
    save_candles,
    initialize_table
)

DB = "memory/invest.db"
INTERVAL_MS = 60_000
ASSETS = ["BTCUSDT", "ETHUSDT", "XRPUSDT"]

lab = StrategyLab()


def get_closed_prices(asset):
    now = int(time.time() * 1000)

    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute("""
            SELECT close, open_time
            FROM market_candles
            WHERE asset = ? AND interval = '1m'
            ORDER BY open_time DESC
            LIMIT 120
        """, (asset,)).fetchall()

    valid = [
        row for row in rows
        if row[1] + INTERVAL_MS <= now
    ]

    valid.reverse()

    return [float(row[0]) for row in valid], valid


def main():
    initialize_table()

    print("=" * 45)
    print("INVEST AI - MARKET SCANNER")
    print("Atualizacao de dados: ATIVA")
    print("=" * 45)

    for asset in ASSETS:
        try:
            candles = fetch_candles(asset, "1m", 120)
            saved = save_candles(asset, candles)

            prices, rows = get_closed_prices(asset)

            if len(prices) < 20:
                print(f"\n{asset}: Dados insuficientes")
                continue

            result = lab.evaluate(prices)

            last_time = datetime.fromtimestamp(
                rows[-1][1] / 1000,
                timezone.utc
            )

            age = (
                int(time.time() * 1000)
                - rows[-1][1]
                - INTERVAL_MS
            ) / 1000

            print(f"\nATIVO: {asset}")
            print("-" * 35)
            print(f"Preco fechado: {prices[-1]}")
            print(f"Regime: {result['regime']}")
            print(f"Sinal: {result['sinal']}")
            print(f"RSI: {result['rsi']}")
            print(f"Decisao: {result['decisao']}")
            print(f"Ultimo candle UTC: {last_time}")
            print(f"Idade do candle fechado: {age:.0f}s")
            print(f"Novos registros: {saved}")
            print("Execucao: DESATIVADA")

        except Exception as error:
            print(f"\nErro em {asset}: {error}")

    print("\nVARREDURA CONCLUIDA")


if __name__ == "__main__":
    main()
