"""
The whole page, run with Streamlit's own test tool.

There is no browser here. The script runs as it would for a visitor, and the
test reads what it put on the page. That takes about a second, so it suits
checks such as "this filter does not crash the page". Anything that depends on
how the page behaves on screen is tested with Playwright instead (see e2e/).
"""

import base64
import gc
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import streamlit as st
from streamlit.proto.Metric_pb2 import Metric as MetricProto
from streamlit.testing.v1 import AppTest

from dashboard.data import load_all_transactions, load_budgets, save_budgets, update_merchant_category
from dashboard.filters import _ingest_upload
from tests.conftest import ROOT, make_csv


def test_every_chart_says_in_words_what_it_shows(open_page):
    words = [chart.proto.alt for chart in open_page().get("plotly_chart")]
    assert len(words) == 7
    assert words[0] == (
        "Spend by Category: Utilities SGD 145; Food & Drink SGD 68; Transport SGD 33; Subscriptions SGD 30; "
        "Health & Wellness SGD 23."
    )
    assert all(": " in text and "SGD" in text or "%" in text for text in words)


@pytest.fixture
def open_page(loaded_db, monkeypatch):
    """A function that opens the page on the sample database."""
    monkeypatch.setattr(sys, "argv", ["app.py", "--db", loaded_db])

    def _open() -> AppTest:
        st.cache_data.clear()
        page = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        assert not page.exception
        return page

    return _open


def multiselect(page: AppTest, label: str):
    return next(m for m in page.multiselect if m.label == label)


def press(page: AppTest, label: str) -> None:
    next(b for b in page.button if b.label == label).click().run()


# The two tables on the page that can be edited
LOG, BUDGETS = 0, 1


def change_cell(page: AppTest, table: int, row: str, column: str, value) -> None:
    """
    Change a cell but do not save it, as a visitor would. The row is found by
    the merchant in the log, and by the category in the budget table.
    """
    editor = page.data_editor[table]
    names = editor.value["Merchant" if table == LOG else "category"].tolist()
    page.session_state[editor.key] = {
        "edited_rows": {names.index(row): {column: value}}, "added_rows": [], "deleted_rows": []
    }
    page.run()


def category_in_log(page: AppTest, merchant: str) -> str:
    log = page.data_editor[LOG].value
    return log.loc[log["Merchant"] == merchant, "Category"].iloc[0]


def budget_limits(page: AppTest) -> tuple[str, dict[str, float]]:
    """The title of the budget chart, and the limit it draws for each category."""
    figures = [json.loads(chart.proto.spec) for chart in page.get("plotly_chart")]
    figure = next(f for f in figures if "Budget" in f["layout"]["title"]["text"])
    trace = next(t for t in figure["data"] if t["name"] == "Budget Limit")
    # Plotly sends a column of numbers in a packed form
    limits = np.frombuffer(base64.b64decode(trace["x"]["bdata"]), trace["x"]["dtype"])
    return figure["layout"]["title"]["text"], dict(zip(trace["y"], limits.tolist()))


class TestNoSpending:
    """Defect 12: the page crashed when there was no spending to draw."""

    def test_selecting_only_income_does_not_crash(self, open_page):
        page = open_page()
        multiselect(page, "Categories").set_value(["Income"]).run()

        assert not page.exception
        assert "Showing 0 expense transactions" in page.caption[0].value

    def test_database_with_only_income_does_not_crash(self, open_page, loaded_db):
        conn = sqlite3.connect(loaded_db)
        conn.execute("DELETE FROM Transactions WHERE amount < 0")
        conn.commit()
        conn.close()

        open_page()  # fails if the page shows an error


@pytest.mark.parametrize(
    "search, rows",
    [
        ("(", 0),                # used to crash the page
        ("GOOGLE*YOUTUBE", 1),   # used to find nothing
        (".com", 1),             # used to match any character before "com"
    ],
)
def test_search_reads_symbols_as_plain_text(open_page, search, rows):
    """Defect 13: the search text was read as a pattern."""
    page = open_page()
    page.text_input(key="txn_log_search").set_value(search).run()

    assert not page.exception
    assert f"{rows} rows shown" in [c.value for c in page.caption]


def test_category_that_appears_after_saving_budgets_gets_a_row(open_page, loaded_db):
    """Defect 14: the budget table only listed the categories saved before."""
    save_budgets(loaded_db, {"Food & Drink": 400.0})
    _ingest_upload(make_csv("2025-02-01,TEO HENG KTV,30.00,,MST"), loaded_db)

    table = open_page().dataframe[-1].value.set_index("category")["monthly_limit"]
    assert table["Food & Drink"] == 400.0
    assert table["Entertainment"] == 0.0


def test_budget_limit_covers_every_month_shown(open_page, loaded_db):
    """Defect 19: one month's limit was compared with several months of spending."""
    save_budgets(loaded_db, {"Food & Drink": 400.0})
    _ingest_upload(make_csv("2025-02-01,FAIRPRICE,30.00,,POS"), loaded_db)
    page = open_page()

    title, limits = budget_limits(page)
    assert title == "Budget vs Actual Spend over 2 months (SGD)"
    assert limits["Food & Drink"] == 800.0

    multiselect(page, "Month(s)").set_value(["2025-02"]).run()
    title, limits = budget_limits(page)
    assert title == "Budget vs Actual Spend (SGD)"
    assert limits["Food & Drink"] == 400.0


class TestUnsavedEdits:
    def test_budget_is_kept_when_someone_else_saves_first(self, open_page, loaded_db):
        """Defect 38: the first visitor's limit was lost, and the page still said it was saved."""
        first, second = open_page(), open_page()
        change_cell(first, BUDGETS, "Transport", "monthly_limit", 30.0)
        change_cell(second, BUDGETS, "Utilities", "monthly_limit", 99.0)
        press(second, "Save Budget Limits")
        press(first, "Save Budget Limits")

        saved = load_budgets(loaded_db).set_index("category")["monthly_limit"].to_dict()
        assert saved == {"Transport": 30.0, "Utilities": 99.0}

    def test_budget_is_kept_when_a_new_category_appears(self, open_page, loaded_db):
        """The same, with a change that moves the rows of the table."""
        page = open_page()
        change_cell(page, BUDGETS, "Transport", "monthly_limit", 30.0)
        _ingest_upload(make_csv("2025-02-01,TEO HENG KTV,30.00,,MST"), loaded_db)
        st.cache_data.clear()
        press(page, "Save Budget Limits")

        saved = load_budgets(loaded_db).set_index("category")["monthly_limit"].to_dict()
        assert saved == {"Transport": 30.0}

    def test_category_is_kept_while_searching(self, open_page):
        """Defect 40: searching for the next merchant threw away the change to the last one."""
        page = open_page()
        change_cell(page, LOG, "WATSONS", "Category", "Shopping")
        page.text_input(key="txn_log_search").set_value("netflix").run()
        assert "1 of them not shown in this table" in page.warning[0].value

        press(page, "Save Category Updates")
        page.text_input(key="txn_log_search").set_value("").run()
        assert category_in_log(page, "WATSONS") == "Shopping"
        assert category_in_log(page, "NETFLIX.COM") == "Subscriptions"

    def test_saved_edit_is_not_applied_again(self, open_page, loaded_db):
        page = open_page()
        change_cell(page, LOG, "WATSONS", "Category", "Shopping")
        press(page, "Save Category Updates")

        update_merchant_category(loaded_db, "WATSONS", "Transport")  # by someone else
        page.run()
        assert category_in_log(page, "WATSONS") == "Transport"
        assert not page.warning


@pytest.mark.parametrize(
    "table, row, column, value, button",
    [
        (BUDGETS, "Transport", "monthly_limit", 30.0, "Save Budget Limits"),
        (LOG, "WATSONS", "Category", "Shopping", "Save Category Updates"),
    ],
)
def test_failed_save_is_reported_and_the_edit_is_kept(
    open_page, loaded_db, monkeypatch, table, row, column, value, button
):
    """Defect 47: while another program was using the database, saving showed a Python error."""
    page = open_page()
    change_cell(page, table, row, column, value)

    other_program = sqlite3.connect(loaded_db, isolation_level=None)
    other_program.execute("BEGIN IMMEDIATE")
    connect = sqlite3.connect
    monkeypatch.setattr(sqlite3, "connect", lambda path, **options: connect(path, timeout=0.1, **options))
    press(page, button)
    assert not page.exception
    assert "not saved" in page.error[0].value

    other_program.rollback()
    other_program.close()
    press(page, button)
    assert not page.error
    assert page.data_editor[table].value[column].tolist().count(value) >= 1


@pytest.mark.parametrize(
    "table, row, column, value, button, message",
    [
        (BUDGETS, "Transport", "monthly_limit", 30.0, "Save Budget Limits", "Budgets successfully updated"),
        (LOG, "WATSONS", "Category", "Shopping", "Save Category Updates", "Categories successfully updated"),
    ],
)
def test_confirmation_survives_another_refresh(open_page, table, row, column, value, button, message):
    """
    Defects 7 and 9. A browser makes the page refresh again shortly after a
    save, sooner or later depending on its speed. Here it always happens.
    """
    page = open_page()
    change_cell(page, table, row, column, value)
    press(page, button)
    page.run()
    assert any(message in success.value for success in page.success)


def test_budget_table_does_not_offer_new_rows(open_page):
    """Defect 42: the category of an added row could not be filled in, so it was saved without one."""
    assert open_page().data_editor[BUDGETS].editing_mode == "fixed"


class TestPublicDemo:
    @pytest.fixture(autouse=True)
    def switch_on(self, monkeypatch):
        monkeypatch.setenv("PUBLIC_DEMO", "1")

    def test_visitors_do_not_see_each_others_changes(self, open_page):
        """All visitors of the public demo used to share one database."""
        first, second = open_page(), open_page()
        change_cell(first, LOG, "WATSONS", "Category", "Shopping")
        press(first, "Save Category Updates")
        second.run()
        assert category_in_log(first, "WATSONS") == "Shopping"
        assert category_in_log(second, "WATSONS") == "Health & Wellness"

    def test_own_changes_stay_while_the_visitor_is_there(self, open_page):
        page = open_page()
        change_cell(page, BUDGETS, "Transport", "monthly_limit", 30.0)
        press(page, "Save Budget Limits")
        page.run()
        assert budget_limits(page)[1]["Transport"] == 30.0

    def test_real_database_is_not_touched(self, open_page, loaded_db):
        page = open_page()
        change_cell(page, LOG, "WATSONS", "Category", "Shopping")
        press(page, "Save Category Updates")
        load_all_transactions.clear()
        merchants = load_all_transactions(loaded_db).set_index("merchant")
        assert merchants.at["WATSONS", "category"] == "Health & Wellness"

    def test_copy_is_deleted_once_the_visitor_is_gone(self, open_page):
        page = open_page()
        folder = Path(page.session_state["demo_folder"].name)
        assert (folder / "finance.db").exists()
        del page
        gc.collect()
        assert not folder.exists()


def test_without_the_switch_the_data_is_still_there_tomorrow(open_page):
    page = open_page()
    change_cell(page, LOG, "WATSONS", "Category", "Shopping")
    press(page, "Save Category Updates")
    assert category_in_log(open_page(), "WATSONS") == "Shopping"


def test_empty_database_still_offers_the_upload_box(open_page, loaded_db):
    """Defect 45: only an error was shown, so the app could not be used without the command line."""
    with sqlite3.connect(loaded_db) as conn:
        conn.execute("DELETE FROM Transactions")
    conn.close()

    page = open_page()
    assert "Upload a bank statement" in page.info[0].value
    assert [box.label for box in page.sidebar.file_uploader] == ["Upload Bank Statement"]


@pytest.mark.parametrize("income, direction", [("100.00", "UP"), ("10.00", "DOWN")])
def test_net_flow_arrow_follows_the_sign(open_page, loaded_db, income, direction):
    """Defect 46: a green arrow pointed up even when more money went out than came in."""
    with sqlite3.connect(loaded_db) as conn:
        conn.execute("DELETE FROM Transactions")
    conn.close()
    _ingest_upload(
        make_csv("2025-02-01,FAIRPRICE,30.00,,POS", f"2025-02-02,ALEX TAN,,{income},ICT"), loaded_db
    )

    net_flow = next(m for m in open_page().metric if "Net Flow" in m.label)
    assert MetricProto.MetricDirection.Name(net_flow.proto.direction) == direction
