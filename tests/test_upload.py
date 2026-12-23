"""
In-app upload: a bad file changes nothing, and a good one leaves no copy behind.
Tested here directly, without the browser, so a failure points at the
ingestion code rather than at the page.
"""

import sqlite3

import pytest

from dashboard.filters import _ingest_upload
from tests.conftest import make_csv

def row_count(db_path: str) -> int:
    conn = sqlite3.connect(db_path)
    n = conn.execute("SELECT COUNT(*) FROM Transactions").fetchone()[0]
    conn.close()
    return n

def test_rejected_file_leaves_the_database_unchanged(loaded_db):
    before = row_count(loaded_db)
    bad_file = make_csv("Alex,alex@example.com,90", header="Name,Email,Score")

    with pytest.raises(ValueError, match="Unsupported CSV format"):
        _ingest_upload(bad_file, loaded_db)

    assert row_count(loaded_db) == before


def test_uploaded_statement_is_not_left_on_disk(loaded_db, tmp_path, monkeypatch):
    """A bank statement is private, so the app must not keep a copy of it."""
    app_folder = tmp_path / "app-folder"
    app_folder.mkdir()
    monkeypatch.chdir(app_folder)

    inserted, _ = _ingest_upload(
        make_csv("2025-02-03,STARBUCKS VIVOCITY,7.80,,POS"), loaded_db
    )

    assert inserted == 1
    assert list(app_folder.iterdir()) == []
