import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path("memory/invest.db")

@contextmanager
def connect():
    """Abre conexao SQLite e garante fechamento, inclusive em excecoes.

    O context manager nativo de sqlite3 controla commit/rollback, mas nao
    fecha a conexao ao sair do bloco. Este wrapper fecha explicitamente.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    try:
        with db:
            yield db
    finally:
        db.close()

def initialize():
    with connect() as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            asset TEXT NOT NULL,
            action TEXT NOT NULL,
            reason TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        db.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            asset TEXT NOT NULL,
            action TEXT NOT NULL,
            amount REAL NOT NULL,
            result REAL DEFAULT 0,
            status TEXT DEFAULT 'SIMULATED',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)
