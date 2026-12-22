import requests
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

BASE_URL = "https://data-api.binance.vision/api/v3/klines"

DB_PATH = Path("memory/invest.db")

ASSETS = ["BTCUSDT", "ETHUSDT", "XRPUSDT"]


def initialize_table():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS market_candles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            asset TEXT NOT NULL,
            interval TEXT NOT NULL,
            open_time INTEGER NOT NULL,
            open REAL NOT NULL,
            high REAL NOT NULL,
            low REAL NOT NULL,
            close REAL NOT NULL,
            volume REAL NOT NULL,
            UNIQUE(asset, interval, open_time)
        )
        """)


def fetch_candles(symbol, interval="1m", limit=100):
    response = requests.get(
        BASE_URL,
        params={
            "symbol": symbol,
            "interval": interval,
            "limit": limit
        },
        timeout=15
    )

    response.raise_for_status()
    data = response.json()

    if not isinstance(data, list) or not data:
        raise ValueError("Resposta de mercado invalida")

    return data


def save_candles(symbol, candles, interval="1m"):
    saved = 0

    with sqlite3.connect(DB_PATH) as db:
        for candle in candles:
            db.execute("""
            INSERT OR IGNORE INTO market_candles
            (asset, interval, open_time, open, high, low, close, volume)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                symbol,
                interval,
                int(candle[0]),
                float(candle[1]),
                float(candle[2]),
                float(candle[3]),
                float(candle[4]),
                float(candle[5])
            ))

            saved += db.execute(
                "SELECT changes()"
            ).fetchone()[0]

    return saved


def main():
    initialize_table()

    print("INVEST AI - MARKET DATA ENGINE")
    print("Horario UTC:", datetime.now(timezone.utc))
    print("-" * 40)

    for asset in ASSETS:
        try:
            candles = fetch_candles(asset)
            saved = save_candles(asset, candles)

            latest = float(candles[-1][4])

            print(f"\nAtivo: {asset}")
            print(f"Preco: {latest}")
            print(f"Candles recebidos: {len(candles)}")
            print(f"Novos registros: {saved}")

        except Exception as error:
            print(f"\nFalha em {asset}: {error}")

    print("\nColeta concluida.")
    print("Execucao financeira: DESATIVADA")


if __name__ == "__main__":
    main()
