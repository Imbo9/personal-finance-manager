"""SQLite persistence layer for transactions and accounts."""
import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

import config


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    Path(config.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = _connect()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS accounts (
            id            TEXT PRIMARY KEY,
            iban          TEXT,
            currency      TEXT,
            name          TEXT,
            institution_id TEXT,
            created_at    TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS transactions (
            id               TEXT PRIMARY KEY,
            account_id       TEXT NOT NULL,
            booking_date     TEXT,
            value_date       TEXT,
            amount           REAL NOT NULL,
            currency         TEXT NOT NULL,
            description      TEXT,
            creditor_name    TEXT,
            debtor_name      TEXT,
            category         TEXT DEFAULT 'Uncategorized',
            merchant_name    TEXT,
            transaction_type TEXT,
            raw_json         TEXT,
            synced_at        TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (account_id) REFERENCES accounts(id)
        );

        CREATE INDEX IF NOT EXISTS idx_tx_date     ON transactions(booking_date);
        CREATE INDEX IF NOT EXISTS idx_tx_account  ON transactions(account_id);
        CREATE INDEX IF NOT EXISTS idx_tx_category ON transactions(category);
    """)
    conn.commit()
    conn.close()


def upsert_account(account: Dict):
    conn = _connect()
    conn.execute(
        """INSERT OR REPLACE INTO accounts (id, iban, currency, name, institution_id)
           VALUES (:id, :iban, :currency, :name, :institution_id)""",
        account,
    )
    conn.commit()
    conn.close()


def upsert_transactions(transactions: List[Dict]) -> int:
    """Insert or replace transactions; preserve manually-set categories."""
    if not transactions:
        return 0
    conn = _connect()
    count = 0
    for tx in transactions:
        existing = conn.execute(
            "SELECT category FROM transactions WHERE id = ?", (tx["id"],)
        ).fetchone()
        if existing and existing["category"] != "Uncategorized":
            tx["category"] = existing["category"]
        conn.execute(
            """INSERT OR REPLACE INTO transactions
               (id, account_id, booking_date, value_date, amount, currency,
                description, creditor_name, debtor_name, category, merchant_name,
                transaction_type, raw_json)
               VALUES
               (:id, :account_id, :booking_date, :value_date, :amount, :currency,
                :description, :creditor_name, :debtor_name, :category, :merchant_name,
                :transaction_type, :raw_json)""",
            tx,
        )
        count += 1
    conn.commit()
    conn.close()
    return count


def get_transactions(
    account_id: str = None,
    date_from: str = None,
    date_to: str = None,
    category: str = None,
    limit: int = None,
) -> List[Dict]:
    conn = _connect()
    query = "SELECT * FROM transactions WHERE 1=1"
    params: List = []
    if account_id:
        query += " AND account_id = ?"; params.append(account_id)
    if date_from:
        query += " AND booking_date >= ?"; params.append(date_from)
    if date_to:
        query += " AND booking_date <= ?"; params.append(date_to)
    if category:
        query += " AND category = ?"; params.append(category)
    query += " ORDER BY booking_date DESC"
    if limit:
        query += f" LIMIT {int(limit)}"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_accounts() -> List[Dict]:
    conn = _connect()
    rows = conn.execute("SELECT * FROM accounts").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_summary_by_category(date_from: str = None, date_to: str = None) -> List[Dict]:
    conn = _connect()
    query = """
        SELECT
            category,
            COUNT(*) AS count,
            SUM(CASE WHEN amount < 0 THEN amount ELSE 0 END) AS total_spent,
            SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END) AS total_income
        FROM transactions
        WHERE 1=1
    """
    params: List = []
    if date_from:
        query += " AND booking_date >= ?"; params.append(date_from)
    if date_to:
        query += " AND booking_date <= ?"; params.append(date_to)
    query += " GROUP BY category ORDER BY total_spent ASC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_category(transaction_id: str, category: str):
    conn = _connect()
    conn.execute(
        "UPDATE transactions SET category = ? WHERE id = ?", (category, transaction_id)
    )
    conn.commit()
    conn.close()
