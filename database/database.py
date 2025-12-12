from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, List

from config import DB_PATH, DATA_DIR
from models.models import AccountConfig

# Ensure data directory exists
DATA_DIR.mkdir(exist_ok=True)


@contextmanager
def get_connection() -> Generator[sqlite3.Connection, None, None]:
    """Context manager for database connections"""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _init_database() -> None:
    """Initialize database tables if not exists"""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                client_secret_path TEXT NOT NULL,
                token_path TEXT NOT NULL,
                proxy TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


# Initialize database on module import
_init_database()


def load_accounts() -> List[AccountConfig]:
    """Load all accounts from database"""
    with get_connection() as conn:
        cursor = conn.execute("SELECT * FROM accounts ORDER BY name")
        accounts: List[AccountConfig] = []
        for row in cursor.fetchall():
            accounts.append(
                AccountConfig(
                    name=row["name"],
                    client_secret_path=Path(row["client_secret_path"]),
                    token_path=Path(row["token_path"]),
                    proxy=row["proxy"] if row["proxy"] else None,
                ).normalize()
            )
        return accounts


def save_account(account: AccountConfig) -> None:
    """Save or update an account"""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO accounts (name, client_secret_path, token_path, proxy, updated_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (
                account.name,
                str(account.client_secret_path),
                str(account.token_path),
                account.proxy,
            ),
        )
        conn.commit()


def delete_account(name: str) -> None:
    """Delete an account by name"""
    with get_connection() as conn:
        conn.execute("DELETE FROM accounts WHERE name = ?", (name,))
        conn.commit()


def account_exists(name: str) -> bool:
    """Check if account exists"""
    with get_connection() as conn:
        cursor = conn.execute(
            "SELECT COUNT(*) as count FROM accounts WHERE name = ?", (name,)
        )
        return cursor.fetchone()["count"] > 0
