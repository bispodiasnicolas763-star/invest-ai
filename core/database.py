import sqlite3
from pathlib import Path

DB_PATH = Path("memory/invest.db")

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DB_PATH)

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
