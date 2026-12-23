import math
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
        params={"symbol": symbol, "interval": interval, "limit": limit},
        timeout=15,
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, list) or not data:
        raise ValueError("Resposta de mercado invalida")
    return data


def save_candles(symbol, candles, interval="1m"):
    """Insere ou atualiza candles; valida OHLCV antes de persistir."""
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("Ativo invalido.")
    if not isinstance(candles, (list, tuple)) or not candles:
        raise ValueError("Lista de candles vazia ou invalida.")

    normalized_symbol = symbol.strip().upper()
    saved = 0
    with sqlite3.connect(DB_PATH) as db:
        for candle in candles:
            if not isinstance(candle, (list, tuple)) or len(candle) < 6:
                raise ValueError("Candle deve conter ao menos 6 campos.")
            try:
                open_time = int(candle[0])
                open_price, high, low, close, volume = (
                    float(candle[i]) for i in range(1, 6)
                )
            except (TypeError, ValueError, OverflowError) as error:
                raise ValueError("Candle contem valores invalidos.") from error

            values = (open_price, high, low, close, volume)
            if any(not math.isfinite(value) for value in values):
                raise ValueError("OHLCV deve conter apenas valores finitos.")
            if min(open_price, high, low, close) <= 0 or volume < 0:
                raise ValueError(
                    "Precos devem ser positivos e volume nao negativo."
                )
            if high < max(open_price, close) or low > min(open_price, close):
                raise ValueError("Relacao OHLC invalida.")
            if high < low:
                raise ValueError("Maxima menor que minima.")

            cursor = db.execute("""
                INSERT INTO market_candles
                (asset, interval, open_time, open, high, low, close, volume)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(asset, interval, open_time) DO UPDATE SET
                    open = excluded.open,
                    high = excluded.high,
                    low = excluded.low,
                    close = excluded.close,
                    volume = excluded.volume
            """, (
                normalized_symbol, interval, open_time,
                open_price, high, low, close, volume,
            ))
            saved += max(cursor.rowcount, 0)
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
            print(f"\\nAtivo: {asset}")
            print(f"Preco: {latest}")
            print(f"Candles recebidos: {len(candles)}")
            print(f"Novos registros: {saved}")
        except Exception as error:
            print(f"\\nFalha em {asset}: {error}")
    print("\\nColeta concluida.")
    print("Execucao financeira: DESATIVADA")


if __name__ == "__main__":
    main()
