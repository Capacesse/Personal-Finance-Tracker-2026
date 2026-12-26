"""
The command line: python etl.py --csv statement.csv [--reset]
"""

import sqlite3
import sys

import pytest

import etl
from core.bootstrap import ensure_database
from dashboard.data import (
    load_all_transactions,
    load_budgets,
    save_budgets,
    update_merchant_category,
)
from tests.conftest import CODES_TXT, SAMPLE_CSV


@pytest.fixture
def run_etl(tmp_path, monkeypatch):
    """A function that runs etl.py on its own database, and that database's path."""
    db = str(tmp_path / "finance.db")
    ensure_database(db)

    def _run(*options: str) -> None:
        monkeypatch.setattr(sys, "argv", ["etl.py", "--db", db, "--codes", str(CODES_TXT), *options])
        etl.main()

    return _run, db


def row_count(db: str) -> int:
    conn = sqlite3.connect(db)
    n = conn.execute("SELECT COUNT(*) FROM Transactions").fetchone()[0]
    conn.close()
    return n


@pytest.mark.parametrize("content", [None, "Name,Email\nAlex,alex@example.com\n"])
def test_reset_with_an_unusable_statement_keeps_the_database(run_etl, tmp_path, content):
    """Defect 36: the database was deleted before the statement was read."""
    run, db = run_etl
    statement = tmp_path / "statement.csv"
    if content:
        statement.write_text(content)

    with pytest.raises(SystemExit, match="Could not import"):
        run("--csv", str(statement), "--reset")
    assert row_count(db) == 13


def test_reset_starts_again_from_the_statement_alone(run_etl, tmp_path):
    run, db = run_etl
    statement = tmp_path / "statement.csv"
    statement.write_text(
        "Transaction Date,Description,Withdrawal Amount,Deposit Amount,Transaction Code\n"
        "2025-02-01,FAIRPRICE,30.00,,POS\n"
    )
    run("--csv", str(statement), "--reset")
    assert row_count(db) == 1


def test_own_categories_and_budgets_survive_a_reset(run_etl):
    """Defect 37: they were deleted, although the milestones say that they survive."""
    run, db = run_etl
    update_merchant_category(db, "WATSONS", "Shopping")
    save_budgets(db, {"Shopping": 50.0})

    run("--csv", str(SAMPLE_CSV), "--reset")

    load_all_transactions.clear()
    transactions = load_all_transactions(db).set_index("merchant")
    assert transactions.at["WATSONS", "category"] == "Shopping"
    assert transactions.at["NETFLIX.COM", "category"] == "Subscriptions"
    assert load_budgets(db).values.tolist() == [["Shopping", 50.0]]
    assert row_count(db) == 13


def test_reset_corrects_a_category_that_was_only_probably_chosen(run_etl):
    """After an update of the app, an old mistake can look like a choice. A reset clears it."""
    run, db = run_etl
    update_merchant_category(db, "WATSONS", "Shopping")
    conn = sqlite3.connect(db)
    conn.execute("UPDATE Merchants SET set_by_user = 2 WHERE name = 'WATSONS'")
    conn.commit()
    conn.close()

    run("--csv", str(SAMPLE_CSV), "--reset")

    load_all_transactions.clear()
    transactions = load_all_transactions(db).set_index("merchant")
    assert transactions.at["WATSONS", "category"] == "Health & Wellness"


def test_reset_deletes_nothing_while_the_database_is_in_use(run_etl, monkeypatch):
    run, db = run_etl
    save_budgets(db, {"Transport": 50.0})
    other_program = sqlite3.connect(db, isolation_level=None)
    other_program.execute("BEGIN IMMEDIATE")
    connect = sqlite3.connect
    monkeypatch.setattr(sqlite3, "connect", lambda path, **options: connect(path, timeout=0.1, **options))

    with pytest.raises(SystemExit, match="Nothing was deleted"):
        run("--csv", str(SAMPLE_CSV), "--reset")

    other_program.rollback()
    other_program.close()
    assert row_count(db) == 13
    assert load_budgets(db).values.tolist() == [["Transport", 50.0]]


def test_reset_replaces_a_damaged_database(run_etl):
    run, db = run_etl
    with open(db, "wb") as file:
        file.write(b"this is not a database" * 100)
    run("--csv", str(SAMPLE_CSV), "--reset")
    assert row_count(db) == 13


def test_summary_agrees_with_the_dashboard(run_etl, tmp_path, capsys):
    """Defect 52: it put every transfer with a person into the category of the first one."""
    run, db = run_etl
    statement = tmp_path / "statement.csv"
    statement.write_text(
        "Transaction Date,Description,Withdrawal Amount,Deposit Amount,Transaction Code\n"
        "2025-02-01,ALEX TAN,,20.00,ICT\n"
        "2025-02-02,ALEX TAN,50.00,,ICT\n"
    )
    run("--csv", str(statement), "--reset")

    printed = [line.split() for line in capsys.readouterr().out.splitlines()]
    assert ["Income", "1", "20.00"] in printed
    assert ["PayNow", "&", "FAST", "1", "-50.00"] in printed


def test_without_reset_new_rows_are_added(run_etl, tmp_path):
    run, db = run_etl
    statement = tmp_path / "statement.csv"
    statement.write_text(SAMPLE_CSV.read_text(encoding="utf-8").rstrip() + "\n2025-02-01,FAIRPRICE,30.00,,POS\n", encoding="utf-8")
    run("--csv", str(statement))
    assert row_count(db) == 14
