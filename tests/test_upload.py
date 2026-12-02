"""
In-app upload: a bad file changes nothing.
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