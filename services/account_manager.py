from __future__ import annotations

from typing import List

from database.database import (
    account_exists,
    delete_account as db_delete_account,
    load_accounts,
    save_account as db_save_account,
)
from models.models import AccountConfig


def save_accounts(accounts: List[AccountConfig]) -> None:
    """Lưu danh sách tài khoản vào database"""
    for account in accounts:
        db_save_account(account)


def delete_account(name: str) -> None:
    """Xóa tài khoản khỏi database"""
    db_delete_account(name)

