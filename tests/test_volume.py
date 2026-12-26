"""
Ten years of bank statements: 18,000 payments instead of 13.

The time limits are more than ten times what a laptop needs. So a slow computer
does not fail these tests, but code that reads the whole database again for
every row does.
"""

import sqlite3
import sys
import time
from datetime import date, timedelta

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from core.loader import build_code_cache, load_transactions, read_transactions
from tests.conftest import ROOT, run_transform

PAYMENTS = 18_000
SHOPS = [
    "FAIRPRICE XTRA SI SGP", "GRAB* GPC-{n:012} SI SGP", "SPOTIFY P1D2E{n:04} SI SGP", "BUS/MRT {n:09} SI SGP",
    "WATSONS SINGAPORE SI SGP", "CAFE {word} SI SGP", "NETFLIX.COM SI SGP", "UNIQLO LONDON GBR",
]


def _statement() -> list[str]:
    """One payment after the other, from 2016 to 2025. Every 150th row is a salary."""
    rows = []
    for n in range(PAYMENTS):
        day = date(2016, 1, 1) + timedelta(days=n * 3653 // PAYMENTS)
        if n % 150 == 0:
            rows.append(f"{day},SALARY ACME PTE LTD,,3500.00,SAL")
            continue
        word = "".join(chr(65 + n // 26**i % 26) for i in range(3))
        shop = SHOPS[n % len(SHOPS)].format(n=n, word=word)
        rows.append(f"{day},{shop} {day:%d%b} 5264-7110-0000-0000,{1 + n % 90}.50,,POS")
    return rows


@pytest.fixture
def ten_years(db_path) -> str:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    start = time.perf_counter()
    inserted, skipped = load_transactions(conn, run_transform(*_statement()), build_code_cache(conn))
    conn.commit()
    saved = read_transactions(conn)
    seconds = time.perf_counter() - start
    conn.close()
    assert (inserted, skipped, len(saved)) == (PAYMENTS, 0, PAYMENTS)
    assert seconds < 40, f"the import took {seconds:.0f} seconds"
    return db_path


def test_the_page_works_with_ten_years(ten_years, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["app.py", "--db", ten_years])
    st.cache_data.clear()
    start = time.perf_counter()
    page = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    seconds = time.perf_counter() - start

    assert not page.exception
    assert "Showing 17,880 expense transactions · 120 months selected" in [c.value for c in page.caption]
    assert seconds < 40, f"the page took {seconds:.0f} seconds"
