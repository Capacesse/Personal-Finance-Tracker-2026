"""
Personal Finance Tracker — CLI ETL Pipeline
=============================================
All business logic now lives in core/.  
This script is the CLI entry-point only:
- argument parsing, 
- DB connection management, 
- seeding,
- reporting.
 
Usage:
    python etl.py                        # uses defaults
    python etl.py --csv my_export.csv    # custom CSV
    python etl.py --reset                # reload everything, keeping your own
                                         # categories and budgets
"""

import argparse
import logging
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path

from core.loader import (
    build_code_cache,
    initialise_schema,
    load_transactions,
    read_transactions,
)
from core.transformer import extract, transform

# ── Configuration ────────────────────────────────────────────────────────────

DEFAULT_CSV = "bank_export.csv"
DEFAULT_DB  = "finance.db"
CODES_TXT_FILE = "DBS Transaction Codes & Descriptions.txt"

# ── Logging ───────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# ── Database helpers ──────────────────────────────────────────────────────────

@contextmanager
def get_connection(db_path: str):
    """
    Context manager that yields a SQLite connection with best-practice
    settings applied, then commits on success or rolls back on any error.

    Best practices enforced here:
    • PRAGMA foreign_keys = ON   — SQLite disables FK checks by default;
                                   we must enable them every connection.
    • Row factory = sqlite3.Row  — lets us access columns by name, not index.
    • Explicit transaction control (commit / rollback) around the caller's work.
    • Connection is always closed via the finally block.
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        log.error("Error detected, transaction rolled back.")
        raise
    finally:
        conn.close()

# ── Code seeding ──────────────────────────────────────────────────────────────
 
def seed_codes(db_path: str, codes_path: str) -> None:
    if not Path(codes_path).exists():
        log.warning("Codes file '%s' not found, code-based categorisation limited.",
                    codes_path)
        return
    try:
        from transaction_codes_loader import load_codes_into_db
        load_codes_into_db(db_path, codes_path)
    except ImportError:
        log.warning("transaction_codes_loader.py not found, skipping.")

# ── What the user has set in the dashboard ────────────────────────────────────

def read_user_choices(db_path: str) -> tuple[list, list]:
    """
    The merchant categories and budgets that the user has chosen. Categories
    that were only probably chosen (see schema.sql) are left to the rules.
    """
    try:
        with get_connection(db_path) as conn:
            initialise_schema(conn)  # an older database may lack a table or column
            categories = conn.execute(
                """
                SELECT m.name, c.name
                FROM   Merchants  m
                JOIN   Categories c ON c.category_id = m.category_id
                WHERE  m.set_by_user = 1
                """
            ).fetchall()
            budgets = conn.execute(
                "SELECT category, monthly_limit FROM Budgets WHERE category IS NOT NULL"
            ).fetchall()
    except sqlite3.OperationalError as error:  # such as "database is locked"
        sys.exit(f"Could not read {db_path}: {error}. Nothing was deleted.")
    except sqlite3.DatabaseError as error:     # a damaged file, a good reason for a reset
        log.warning("Your categories and budgets could not be read (%s).", error)
        return [], []
    return [tuple(row) for row in categories], [tuple(row) for row in budgets]


def restore_user_choices(conn: sqlite3.Connection, categories: list, budgets: list) -> None:
    """Put them into a new database. Do this before loading any transactions."""
    conn.executemany(
        """
        INSERT INTO Merchants (name, category_id, set_by_user)
        SELECT ?, category_id, 1 FROM Categories WHERE name = ?
        """,
        categories,
    )
    conn.executemany(
        "INSERT OR REPLACE INTO Budgets (category, monthly_limit) VALUES (?, ?)", budgets
    )

# ── Reporting ─────────────────────────────────────────────────────────────────
 
def print_summary(db_path: str) -> None:
    with get_connection(db_path) as conn:
        df = read_transactions(conn)

    by_category = df.groupby("category")["amount"].agg(["count", "sum"]).sort_values("sum")
    total         = len(df) or 1
    coded         = int(df["transaction_code"].notna().sum())
    uncategorised = int((df["category"] == "Uncategorised").sum())

    print("\n" + "─" * 60)
    print(f"  {'CATEGORY':<28} {'TXNs':>5}  {'TOTAL (SGD)':>14}")
    print("─" * 60)
    for category, row in by_category.iterrows():
        print(f"  {category:<28} {int(row['count']):>5}  {row['sum']:>14.2f}")
    print("─" * 60)
    print(f"  Code coverage   : {coded}/{total} "
          f"({100*coded//total}%)")
    print(f"  Unique merchants: {df['merchant'].nunique()}")
    print(f"  Uncategorised   : {uncategorised}/{total} "
          f"({100*uncategorised//total}%)\n")

# ── CLI ───────────────────────────────────────────────────────────────────────

def parse_args():
    p = argparse.ArgumentParser(description="Personal Finance ETL pipeline")
    p.add_argument("--csv",   default=DEFAULT_CSV,    help="Bank CSV export")
    p.add_argument("--db",    default=DEFAULT_DB,     help="SQLite database path")
    p.add_argument("--codes", default=CODES_TXT_FILE, help="DBS transaction codes txt")
    p.add_argument("--reset", action="store_true",
                   help="Start again from this CSV alone. Your own categories and "
                        "budgets are kept")
    return p.parse_args()

def main():
    args = parse_args()

    # The statement is read before anything is deleted. If that fails, the
    # existing database is still there.
    try:
        raw_df   = extract(args.csv)                     # Step 1: Extract
        clean_df = transform(raw_df)                     # Step 2: Transform
    except (OSError, ValueError) as error:
        sys.exit(f"Could not import {args.csv}: {error}")

    categories, budgets = [], []
    if args.reset and Path(args.db).exists():
        categories, budgets = read_user_choices(args.db)
        Path(args.db).unlink()
        log.info("Existing database deleted (--reset).")

    # ── Pipeline ─────────────────────────────────────────────────────────────

    with get_connection(args.db) as conn:
        initialise_schema(conn)                          # DDL
        restore_user_choices(conn, categories, budgets)
 
    seed_codes(args.db, args.codes)                      # seed TransactionCodes
 
    with get_connection(args.db) as conn:
        code_cache           = build_code_cache(conn)
        inserted, skipped    = load_transactions(        # Step 3: Load
            conn, clean_df, code_cache
        )
 
    log.info("Inserted: %d  |  Skipped (duplicates): %d", inserted, skipped)
    print_summary(args.db)
    log.info("Pipeline complete.")
 
if __name__ == "__main__":
    main()