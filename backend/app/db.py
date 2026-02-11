from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator


def get_db_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "app.db"


def get_connection() -> sqlite3.Connection:
    database_path = get_db_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path.as_posix())
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def connection_scope() -> Generator[sqlite3.Connection, None, None]:
    connection = get_connection()
    try:
        yield connection
    finally:
        connection.close()


def ensure_schema() -> None:
    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS summaries (
                session_id INTEGER PRIMARY KEY,
                summary TEXT,
                updated_at TEXT,
                FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS sample_sales (
                month TEXT PRIMARY KEY,
                amount REAL NOT NULL
            );
            """
        )
        existing = conn.execute("SELECT COUNT(1) AS cnt FROM sample_sales").fetchone()["cnt"]
        if existing == 0:
            conn.executemany(
                "INSERT INTO sample_sales (month, amount) VALUES (?, ?)",
                [
                    ("2025-10", 120.0),
                    ("2025-11", 86.0),
                    ("2025-12", 150.0),
                    ("2026-01", 132.0),
                    ("2026-02", 98.0),
                    ("2026-03", 168.0),
                ],
            )
        conn.commit()
    finally:
        conn.close()
