from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import List

from models.models import AccountConfig

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "youtube.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_database() -> None:
    """Khởi tạo database và tạo bảng nếu chưa có"""
    conn = get_connection()
    try:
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
    finally:
        conn.close()


def load_accounts() -> List[AccountConfig]:
    """Load tất cả tài khoản từ database"""
    init_database()
    conn = get_connection()
    try:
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
    finally:
        conn.close()


def save_account(account: AccountConfig) -> None:
    """Lưu hoặc cập nhật một tài khoản"""
    init_database()
    conn = get_connection()
    try:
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
    finally:
        conn.close()


def delete_account(name: str) -> None:
    """Xóa một tài khoản theo tên"""
    init_database()
    conn = get_connection()
    try:
        conn.execute("DELETE FROM accounts WHERE name = ?", (name,))
        conn.commit()
    finally:
        conn.close()


def account_exists(name: str) -> bool:
    """Kiểm tra tài khoản có tồn tại không"""
    init_database()
    conn = get_connection()
    try:
        cursor = conn.execute("SELECT COUNT(*) as count FROM accounts WHERE name = ?", (name,))
        return cursor.fetchone()["count"] > 0
    finally:
        conn.close()



