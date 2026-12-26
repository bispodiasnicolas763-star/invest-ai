import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://data-api.binance.vision/api/v3/klines"

DB_PATH = Path("memory/invest.db")

ASSETS = ["BTCUSDT", "ETHUSDT", "XRPUSDT"]


def initialize_table():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with closing(sqlite3.connect(DB_PATH)) as db:
        with db:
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
    """Busca klines publicos com urllib; nao exige requests nem credenciais."""
    supported = {"1m", "3m", "5m", "15m", "30m", "1h", "4h", "1d"}
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol deve ser texto nao-vazio")
    if not isinstance(interval, str) or interval not in supported:
        raise ValueError("interval nao suportado")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
        raise ValueError("limit deve ser inteiro entre 1 e 1000")

    query = urlencode({
        "symbol": symbol.strip().upper(),
        "interval": interval,
        "limit": limit,
    })
    request = Request(
        f"{BASE_URL}?{query}",
        headers={"User-Agent": "invest-ai-legacy/0.2"},
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = response.read()
        data = json.loads(payload.decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError) as exc:
        raise RuntimeError(f"Falha ao coletar candles publicos: {exc}") from exc

    if not isinstance(data, list) or not data:
        raise ValueError("Resposta de mercado invalida")
    return data


def save_candles(symbol, candles, interval="1m"):
    saved = 0

    with closing(sqlite3.connect(DB_PATH)) as db:
        with db:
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
