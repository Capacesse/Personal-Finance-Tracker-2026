"""
First-run setup: a missing database is built from the sample CSV.
"""

import sqlite3
import threading
import time
from pathlib import Path

import pytest

from core import bootstrap
from core.bootstrap import ensure_database
from core.loader import read_transactions


def row_count(path: str) -> int:
    conn = sqlite3.connect(path)
    n = conn.execute("SELECT COUNT(*) FROM Transactions").fetchone()[0]
    conn.close()
    return n


def test_missing_database_is_created_with_sample_data(tmp_path):
    path = str(tmp_path / "new.db")
    assert ensure_database(path) is True
    assert row_count(path) == 13


def test_existing_database_is_left_alone(tmp_path):
    path = str(tmp_path / "new.db")
    ensure_database(path)

    conn = sqlite3.connect(path)
    conn.execute("DELETE FROM Transactions WHERE amount > 0")
    conn.commit()
    conn.close()
    before = row_count(path)

    assert ensure_database(path) is False
    assert row_count(path) == before


def test_database_of_an_earlier_version_is_updated(tmp_path):
    """
    An older database does not say which categories the user chose. They can be
    recognised by a category that differs from what the rules give.
    """
    path = str(tmp_path / "new.db")
    ensure_database(path)
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        UPDATE Merchants SET category_id = (SELECT category_id FROM Categories WHERE name = 'Shopping')
        WHERE  name = 'WATSONS';
        -- Merchants as it was before the column was added
        CREATE TEMP TABLE Saved AS SELECT merchant_id, name, category_id FROM Merchants;
        DROP TABLE Merchants;
        CREATE TABLE Merchants (
            merchant_id   INTEGER PRIMARY KEY,
            name          TEXT    NOT NULL UNIQUE,
            category_id   INTEGER NOT NULL
                          REFERENCES Categories(category_id)
                          ON UPDATE CASCADE
                          ON DELETE RESTRICT
        );
        INSERT INTO Merchants SELECT * FROM Saved;
        DROP TABLE Budgets;
        DELETE FROM TransactionCodes WHERE code = 'ACOE';
        """
    )
    conn.close()

    assert ensure_database(path) is False

    conn = sqlite3.connect(path)
    marked = conn.execute("SELECT name, set_by_user FROM Merchants WHERE set_by_user > 0").fetchall()
    assert marked == [("WATSONS", 2)]  # 2 means "probably"
    transactions = read_transactions(conn).set_index("merchant")["category"]
    assert transactions["WATSONS"] == "Shopping"
    assert transactions["SPOTIFY"] == "Subscriptions"
    assert conn.execute("SELECT COUNT(*) FROM Budgets").fetchone() == (0,)
    assert conn.execute("SELECT COUNT(*) FROM TransactionCodes WHERE code = 'ACOE'").fetchone() == (1,)
    conn.close()
    assert row_count(path) == 13


def test_empty_file_gets_tables(tmp_path):
    """An empty file is left behind if something stops while it creates a database."""
    path = tmp_path / "new.db"
    path.touch()
    assert ensure_database(str(path)) is False
    assert row_count(str(path)) == 0


def test_demo_database_has_transaction_codes(tmp_path):
    path = str(tmp_path / "new.db")
    ensure_database(path)
    conn = sqlite3.connect(path)
    n = conn.execute("SELECT COUNT(*) FROM TransactionCodes").fetchone()[0]
    conn.close()
    assert n > 100


def test_failed_setup_leaves_no_half_built_database(tmp_path):
    path = str(tmp_path / "new.db")
    with pytest.raises(Exception):
        ensure_database(path, sample_csv=tmp_path / "does_not_exist.csv")
    assert not Path(path).exists()
    assert list(tmp_path.iterdir()) == []  # no temporary file either


def test_database_only_appears_when_it_is_complete(tmp_path, monkeypatch):
    """Defect 8: its file was there before its tables and rows were."""
    path = tmp_path / "new.db"
    real_load = bootstrap.load_transactions

    def load(*args):
        assert not path.exists()
        return real_load(*args)

    monkeypatch.setattr(bootstrap, "load_transactions", load)
    ensure_database(str(path))
    assert row_count(str(path)) == 13


def test_visitor_arriving_during_first_run_gets_the_full_data(tmp_path, monkeypatch):
    """
    Two visitors open the app before any database exists, and the second one
    arrives while the first is still building it.
    """
    path = str(tmp_path / "new.db")
    build_started = threading.Event()
    real_schema = bootstrap.initialise_schema

    def slow_schema(conn):
        build_started.set()
        time.sleep(0.3)
        real_schema(conn)

    monkeypatch.setattr(bootstrap, "initialise_schema", slow_schema)

    first_visitor = threading.Thread(target=ensure_database, args=(path,))
    first_visitor.start()
    assert build_started.wait(timeout=5)

    second_visitor_built_it = ensure_database(path)
    rows_seen = row_count(path)
    first_visitor.join()

    assert second_visitor_built_it is False
    assert rows_seen == 13
