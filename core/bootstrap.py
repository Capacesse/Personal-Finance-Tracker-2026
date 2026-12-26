"""
core/bootstrap.py
=================
First-run setup. If no database exists yet, build one from the bundled
sample CSV so the dashboard has something to show.

Without this, someone who opens a fresh clone or the public demo would see an
empty page.
"""

import logging
import sqlite3
import threading
from pathlib import Path

from core.loader import build_code_cache, initialise_schema, is_up_to_date, load_transactions
from core.transformer import extract, transform

log = logging.getLogger(__name__)

_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_CSV = _ROOT / "bank_export_sample.csv"
CODES_TXT = _ROOT / "DBS Transaction Codes & Descriptions.txt"

# Streamlit runs each visitor in a separate thread. Only one of them may build
# the database; the others wait here until it is ready.
_BUILD_LOCK = threading.Lock()


def ensure_database(
    db_path: str,
    sample_csv: Path = SAMPLE_CSV,
    codes_path: Path = CODES_TXT,
) -> bool:
    """
    Create and seed the database if it does not exist.

    Returns True if a demo database was created, False if one was already
    there. An existing database keeps all its data. If it was made by an
    earlier version of the app, whatever that version lacks is added.

    Safe when several visitors arrive at once: the database is built under a
    temporary name and only renamed when it is complete, so nobody can open
    one that exists but has no tables or rows yet.
    """
    target = Path(db_path)
    with _BUILD_LOCK:
        # Another visitor may have finished building it while this one waited.
        if target.exists():
            _update(target, codes_path)
            return False

        log.info("No database at %s, building demo data from %s", target, sample_csv)

        building = target.with_name(f"{target.stem}.building.db")
        building.unlink(missing_ok=True)  # left behind if a build was killed

        conn = sqlite3.connect(building)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            _create_tables(conn, codes_path)
            clean_df = transform(extract(str(sample_csv)))
            load_transactions(conn, clean_df, build_code_cache(conn))
            conn.commit()
        except Exception:
            conn.close()
            building.unlink(missing_ok=True)
            raise
        conn.close()
        building.replace(target)
        return True


def _create_tables(conn: sqlite3.Connection, codes_path: Path) -> None:
    """Add every table, column and bank code that is not there yet."""
    initialise_schema(conn)
    if Path(codes_path).exists():
        # Imported here because the module lives at the repo root.
        from transaction_codes_loader import parse_codes_file, seed_transaction_codes

        seed_transaction_codes(conn, parse_codes_file(str(codes_path)))


def _update(database: Path, codes_path: Path) -> None:
    """Bring a database made by an earlier version of the app up to date."""
    conn = sqlite3.connect(database)
    conn.row_factory = sqlite3.Row
    try:
        if not is_up_to_date(conn):
            _create_tables(conn, codes_path)
            conn.commit()
    finally:
        conn.close()
