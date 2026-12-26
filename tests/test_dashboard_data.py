"""
Dashboard data layer: the filtered views and aggregations behind the charts.
These functions take DataFrames, so they are tested without starting Streamlit.
"""

import sqlite3

import pandas as pd
import pytest

from core import categoriser
from dashboard.data import (
    FilterState,
    add_missing_budget_rows,
    agg_by_category,
    agg_category_share,
    agg_cumulative_spend,
    get_budget_variance,
    get_expense_view,
    get_full_view,
    get_month_scoped,
    load_all_transactions,
    load_budgets,
    save_budgets,
    update_merchant_category,
)
from dashboard.filters import _ingest_upload
from tests.conftest import make_csv

ALL_CATEGORIES = [
    "Cash Withdrawals", "Food & Drink", "Health & Wellness", "Income",
    "Subscriptions", "Transfers", "Transport", "Utilities",
]


def state(**overrides) -> FilterState:
    defaults = dict(
        selected_months=["2025-01"],
        selected_categories=ALL_CATEGORIES,
        show_transfers=False,
        show_income=False,
    )
    return FilterState(**{**defaults, **overrides})


@pytest.fixture
def df_all(loaded_db) -> pd.DataFrame:
    load_all_transactions.clear()
    return load_all_transactions(loaded_db)


class TestLoading:
    def test_missing_database_returns_empty_frame(self, tmp_path):
        load_all_transactions.clear()
        assert load_all_transactions(str(tmp_path / "nope.db")).empty

    def test_card_numbers_are_masked(self, df_all):
        """Defect 30: the log and the CSV export showed them in full."""
        assert not df_all["description"].str.contains(r"\d{4}-\d{4}-\d{4}-\d{4}").any()
        netflix = df_all.loc[df_all["merchant"] == "NETFLIX.COM", "description"].item()
        assert netflix == "NETFLIX.COM SI SGP 09JAN XXXX-XXXX-XXXX-0000 000000"

    def test_all_rows_loaded_with_helper_columns(self, df_all):
        assert len(df_all) == 13
        assert {"month", "day", "is_expense"} <= set(df_all.columns)
        assert set(df_all["month"]) == {"2025-01"}


    @pytest.mark.parametrize("first_row", ["received", "paid"])
    def test_direction_decides_the_category_of_each_transfer(self, loaded_db, first_row):
        """
        Defect 20: the first transfer with a person decided the category of all
        later ones, so paying a friend who had paid you before was "Income".
        """
        received = "2025-02-01,ALEX TAN,,20.00,ICT"
        paid = "2025-02-02,ALEX TAN,50.00,,ICT"
        rows = [received, paid] if first_row == "received" else [paid, received]
        _ingest_upload(make_csv(*rows), loaded_db)

        load_all_transactions.clear()
        df = load_all_transactions(loaded_db)
        alex = df[df["merchant"] == "ALEX TAN"].set_index("amount")["category"].to_dict()
        assert alex == {20.0: "Income", -50.0: "PayNow & FAST"}

    def test_purchase_counts_as_spending_even_if_the_merchant_once_paid_you(self, loaded_db):
        """Defect 20 again: the purchase was filed as Income and hidden from spending."""
        _ingest_upload(
            make_csv("2025-02-01,LIM BAKERY,,20.00,ICT", "2025-02-02,LIM BAKERY,8.00,,POS"), loaded_db
        )
        load_all_transactions.clear()
        df = load_all_transactions(loaded_db)
        spending = get_expense_view(df, state(selected_months=["2025-02"]))
        assert spending[["merchant", "amount", "category"]].values.tolist() == [
            ["LIM BAKERY", -8.0, "Food & Drink"]
        ]

    def test_category_chosen_by_the_user_applies_to_both_directions(self, loaded_db):
        _ingest_upload(
            make_csv("2025-02-01,ALEX TAN,,20.00,ICT", "2025-02-02,ALEX TAN,50.00,,ICT"), loaded_db
        )
        update_merchant_category(loaded_db, "ALEX TAN", "Food & Drink")
        df = load_all_transactions(loaded_db)
        assert set(df.loc[df["merchant"] == "ALEX TAN", "category"]) == {"Food & Drink"}


class TestFilteredViews:
    def test_expense_view_hides_transfers_and_cash_by_default(self, df_all):
        view = get_expense_view(df_all, state())
        assert not set(view["category"]) & {"Transfers", "Cash Withdrawals", "Income"}
        assert view["amount"].sum() == pytest.approx(-298.45)

    def test_expense_view_includes_transfers_when_toggled(self, df_all):
        view = get_expense_view(df_all, state(show_transfers=True))
        assert view["amount"].sum() == pytest.approx(-548.45)

    def test_expense_view_never_contains_income(self, df_all):
        view = get_expense_view(df_all, state(show_transfers=True, show_income=True))
        assert (view["amount"] < 0).all()

    def test_category_filter_narrows_expense_view(self, df_all):
        view = get_expense_view(df_all, state(selected_categories=["Subscriptions"]))
        assert len(view) == 3
        assert view["amount"].sum() == pytest.approx(-29.95)

    def test_full_view_hides_income_by_default(self, df_all):
        assert len(get_full_view(df_all, state())) == 11

    def test_full_view_shows_income_when_toggled(self, df_all):
        assert len(get_full_view(df_all, state(show_income=True))) == 13

    def test_month_filter_with_no_matching_month_is_empty(self, df_all):
        assert get_month_scoped(df_all, state(selected_months=["2030-01"])).empty

    def test_month_scope_ignores_category_filter(self, df_all):
        """KPIs use this view, so income must survive a category filter."""
        view = get_month_scoped(df_all, state(selected_categories=["Subscriptions"]))
        assert len(view) == 13


class TestAggregations:
    def test_category_totals_are_positive_and_sorted(self, df_all):
        cat = agg_by_category(get_expense_view(df_all, state()))
        assert cat.iloc[0]["category"] == "Utilities"
        assert cat.iloc[0]["spent"] == pytest.approx(145.00)
        assert cat["spent"].is_monotonic_decreasing

    def test_category_shares_sum_to_100(self, df_all):
        share = agg_category_share(get_expense_view(df_all, state()))
        assert share["share_pct"].sum() == pytest.approx(100.0, abs=0.5)

    def test_category_share_of_empty_view_does_not_divide_by_zero(self, df_all):
        share = agg_category_share(df_all.iloc[0:0])
        assert share.empty

    def test_cumulative_spend_ends_at_total_spend(self, df_all):
        cum = agg_cumulative_spend(get_expense_view(df_all, state()))
        assert cum["cumulative_spend"].iloc[-1] == pytest.approx(298.45)
        assert cum["cumulative_spend"].is_monotonic_increasing


def limits(db_path: str) -> dict[str, float]:
    return load_budgets(db_path).set_index("category")["monthly_limit"].to_dict()


class TestBudgets:
    def test_budgets_round_trip_through_database(self, loaded_db):
        save_budgets(loaded_db, {"Food & Drink": 100.0, "Transport": 20.0})
        assert limits(loaded_db) == {"Food & Drink": 100.0, "Transport": 20.0}

    def test_saving_one_limit_leaves_the_others_alone(self, loaded_db):
        save_budgets(loaded_db, {"Food & Drink": 100.0, "Transport": 20.0})
        save_budgets(loaded_db, {"Transport": 30.0})
        assert limits(loaded_db) == {"Food & Drink": 100.0, "Transport": 30.0}

    def test_emptied_limit_counts_as_no_limit(self, loaded_db):
        save_budgets(loaded_db, {"Transport": 20.0})
        save_budgets(loaded_db, {"Transport": None})
        assert limits(loaded_db) == {"Transport": 0.0}

    def test_failed_save_keeps_every_limit(self, loaded_db):
        """Defect 39: a save that failed halfway erased all limits."""
        save_budgets(loaded_db, {"Food & Drink": 100.0, "Transport": 20.0})
        with pytest.raises(ValueError):
            save_budgets(loaded_db, {"Food & Drink": 150.0, "Transport": "not a number"})
        assert limits(loaded_db) == {"Food & Drink": 100.0, "Transport": 20.0}

    def test_rows_without_a_category_are_ignored(self, loaded_db):
        """Defect 42: earlier versions could save a limit without a category."""
        conn = sqlite3.connect(loaded_db)
        conn.execute("INSERT INTO Budgets (category, monthly_limit) VALUES (NULL, 50.0)")
        conn.commit()
        conn.close()
        assert limits(loaded_db) == {}

    def test_missing_categories_get_a_row_and_saved_limits_are_kept(self):
        saved = pd.DataFrame({"category": ["Transport"], "monthly_limit": [30.0]})
        table = add_missing_budget_rows(saved, ["Utilities", "Transport", "Food & Drink"])
        assert table.to_dict("list") == {
            "category": ["Food & Drink", "Transport", "Utilities"],  # always alphabetical
            "monthly_limit": [0.0, 30.0, 0.0],
        }

    def test_limits_are_multiplied_by_the_number_of_months(self, df_all):
        budgets = pd.DataFrame({"category": ["Transport"], "monthly_limit": [20.0]})
        spending = get_expense_view(df_all, state())
        row = get_budget_variance(spending, budgets, months=3).set_index("category").loc["Transport"]
        assert row["remaining"] == pytest.approx(27.30)   # 3 x 20.00 - 32.70

    def test_variance_flags_overspent_category_first(self, df_all):
        budgets = pd.DataFrame(
            {"category": ["Food & Drink", "Transport"], "monthly_limit": [100.0, 20.0]}
        )
        variance = get_budget_variance(get_expense_view(df_all, state()), budgets)
        transport = variance.set_index("category").loc["Transport"]
        assert transport["remaining"] == pytest.approx(-12.70)   # 20.00 - 32.70
        assert transport["utilisation_pct"] > 100

        food = variance.set_index("category").loc["Food & Drink"]
        assert food["remaining"] == pytest.approx(32.30)         # 100.00 - 67.70


class TestCategoryOverride:
    def test_recategorising_a_merchant_moves_its_transactions(self, loaded_db):
        update_merchant_category(loaded_db, "WATSONS", "Shopping")
        load_all_transactions.clear()
        df = load_all_transactions(loaded_db)
        assert df.loc[df["merchant"] == "WATSONS", "category"].tolist() == ["Shopping"]

    @pytest.mark.parametrize("category", ["PayNow & FAST", "Income"])
    def test_every_category_can_be_chosen_for_someone_you_pay_and_who_pays_you(self, loaded_db, category):
        """Defect 41: choosing the category of the first transfer changed nothing."""
        _ingest_upload(
            make_csv("2025-02-01,ALEX TAN,20.00,,ICT", "2025-02-02,ALEX TAN,,50.00,ICT"), loaded_db
        )
        update_merchant_category(loaded_db, "ALEX TAN", category)
        load_all_transactions.clear()
        df = load_all_transactions(loaded_db)
        assert df.loc[df["merchant"] == "ALEX TAN", "category"].tolist() == [category] * 2

    def test_new_keyword_counts_without_a_reset(self, loaded_db, monkeypatch):
        """The dashboard advises adding a keyword. It must work on data that is already loaded."""
        _ingest_upload(make_csv("2025-02-01,LIAN HUAT TRADING,20.00,,MST"), loaded_db)
        monkeypatch.setitem(categoriser.MERCHANT_CATEGORY_MAP, "lian huat", "Shopping")
        load_all_transactions.clear()
        df = load_all_transactions(loaded_db)
        assert df.loc[df["merchant"] == "LIAN HUAT TRADING", "category"].tolist() == ["Shopping"]

    def test_unknown_category_name_changes_nothing(self, loaded_db):
        update_merchant_category(loaded_db, "WATSONS", "Not A Real Category")
        load_all_transactions.clear()
        df = load_all_transactions(loaded_db)
        assert df.loc[df["merchant"] == "WATSONS", "category"].tolist() == ["Health & Wellness"]
