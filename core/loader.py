"""
core/loader.py
==============
Creates and updates the database, inserts transactions and reads them back.
Used by both etl.py and the dashboard.
"""

import logging
import sqlite3
from pathlib import Path

import pandas as pd

from core.categoriser import categorise

log = logging.getLogger(__name__)

_SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def initialise_schema(conn: sqlite3.Connection,
                      schema_path: Path | None = None) -> None:
    """Apply DDL. Safe to call on every run (all statements use IF NOT EXISTS)."""
    path = schema_path or _SCHEMA_PATH
    conn.executescript(path.read_text(encoding="utf-8"))
    if not is_up_to_date(conn):
        _add_set_by_user(conn)
    log.info("Schema applied.")


def is_up_to_date(conn: sqlite3.Connection) -> bool:
    """Was this database made, or already updated, by this version of the app?"""
    columns = [column[1] for column in conn.execute("PRAGMA table_info(Merchants)")]
    return "set_by_user" in columns


def _add_set_by_user(conn: sqlite3.Connection) -> None:
    """
    Add Merchants.set_by_user to a database made before that column existed.

    Such a database does not say which categories the user chose. A choice can
    only be recognised by a category that differs from the rule for the
    merchant's first transaction. But the rule may also have changed since, so
    these merchants are only marked as "probably" (2).
    """
    conn.execute("ALTER TABLE Merchants ADD COLUMN set_by_user INTEGER NOT NULL DEFAULT 0")
    code_cache = build_code_cache(conn)
    first_transactions = conn.execute(
        """
        SELECT m.merchant_id, c.name, t.transaction_code, t.description, t.amount
        FROM   Merchants    m
        JOIN   Categories   c ON c.category_id = m.category_id
        JOIN   Transactions t ON t.transaction_id =
               (SELECT MIN(transaction_id) FROM Transactions WHERE merchant_id = m.merchant_id)
        """
    ).fetchall()
    probably_chosen = [
        (merchant_id,)
        for merchant_id, category, code, description, amount in first_transactions
        if category != categorise(code, description, amount, code_cache)
    ]
    conn.executemany("UPDATE Merchants SET set_by_user = 2 WHERE merchant_id = ?", probably_chosen)


def build_code_cache(conn: sqlite3.Connection) -> dict[str, str]:
    """Load TransactionCodes → category_name into a dict for O(1) lookup."""
    rows = conn.execute(
        """
        SELECT tc.code, c.name
        FROM   TransactionCodes tc
        JOIN   Categories       c ON tc.category_id = c.category_id
        """
    ).fetchall()
    cache = {code.upper(): cat for code, cat in rows}
    log.info("Code cache: %d entries.", len(cache))
    return cache


def load_transactions(conn: sqlite3.Connection,
                      df: pd.DataFrame,
                      code_cache: dict[str, str]) -> tuple[int, int]:
    """
    Insert cleaned rows into Categories → Merchants → Transactions.

    Uses INSERT OR IGNORE on transaction_hash so re-importing the same
    CSV never creates duplicate rows.

    Returns (inserted, skipped) counts.
    """
    inserted = skipped = 0

    for _, row in df.iterrows():
        code     = row["transaction_code"]
        category = categorise(
            code, row["description"], row["amount"], code_cache
        )

        category_id = _get_or_create(
            conn, "Categories", "name", "category_id", category
        )
        merchant_id = _get_or_create(
            conn, "Merchants", "name", "merchant_id", row["merchant_name"],
            extra={"category_id": category_id},
        )

        # Only store code as FK if it's confirmed in TransactionCodes
        code_fk = (
            code if (isinstance(code, str) and code in code_cache) else None
        )

        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO Transactions
                (transaction_date, amount, description,
                 merchant_id, transaction_code, transaction_hash)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                row["transaction_date"],
                row["amount"],
                row["description"],
                merchant_id,
                code_fk,
                row["transaction_hash"],
            ),
        )
        if cursor.rowcount == 1:
            inserted += 1
        else:
            skipped += 1   # hash already existed — duplicate silently ignored

    log.info("Load complete: %d inserted, %d duplicate(s) skipped.",
             inserted, skipped)
    return inserted, skipped


def read_transactions(conn: sqlite3.Connection) -> pd.DataFrame:
    """
    Every transaction with its merchant and category, the newest first.

    The database keeps one category per merchant, but one merchant can need
    several, such as a friend you pay and who also pays you. So every
    transaction is put through the category rules again, and the merchant's
    category is only used once the user has chosen it.
    """
    df = pd.read_sql_query(
        """
        SELECT t.transaction_id,
               t.transaction_date,
               t.amount,
               t.description,
               t.transaction_code,
               tc.description  AS code_description,
               m.name          AS merchant,
               m.set_by_user,
               c.name          AS category
        FROM   Transactions   t
        JOIN   Merchants      m  ON t.merchant_id      = m.merchant_id
        JOIN   Categories     c  ON m.category_id      = c.category_id
        LEFT JOIN TransactionCodes tc ON t.transaction_code = tc.code
        ORDER  BY t.transaction_date DESC
        """,
        conn,
        parse_dates=["transaction_date"],
    )
    code_cache = build_code_cache(conn)
    by_rule = pd.Series(
        [
            categorise(code, description, amount, code_cache)
            for code, description, amount in zip(df["transaction_code"], df["description"], df["amount"])
        ],
        index=df.index,
        dtype="str",
    )
    df["category"] = df["category"].where(df["set_by_user"] > 0, by_rule)
    return df.drop(columns="set_by_user")


def _get_or_create(conn, table, name_col, id_col, name, extra=None):
    """Fetch PK by name or insert and return the new PK."""
    extra = extra or {}
    row = conn.execute(
        f"SELECT {id_col} FROM {table} WHERE {name_col} = ?", (name,)
    ).fetchone()
    if row:
        return row[0]
    cols  = name_col + (", " + ", ".join(extra) if extra else "")
    marks = "?" + (", ?" * len(extra))
    cur   = conn.execute(
        f"INSERT INTO {table} ({cols}) VALUES ({marks})",
        (name, *extra.values()),
    )
    return cur.lastrowid
