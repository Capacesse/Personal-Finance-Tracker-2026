"""
Charts: colours, axes, and what they say in words.

The numbers behind the charts are tested in test_dashboard_data.py. Whether
labels fit on screen needs a real browser: see e2e/tests/01-dashboard.spec.ts.
"""

import pandas as pd

from dashboard.charts import (
    build_budget_vs_actual_chart,
    build_category_bar,
    build_category_share_bar,
    build_cumulative_spend_chart,
    build_daily_spend_bar,
    build_income_vs_spend_bar,
    build_monthly_trend_bar,
    build_top_merchants_bar,
)
from dashboard.data import load_category_names


def _colours(fig) -> dict[str, str]:
    return {trace.name: trace.marker.color for trace in fig.data}


def _spending_charts(categories: list[str]) -> list:
    """Every chart that colours by category, for one SGD 10 payment in each."""
    df = pd.DataFrame({
        "category": categories,
        "merchant": [f"Shop {c}" for c in categories],
        "month": "2025-01", "day": 1,
        "spent": 10.0, "total": 10.0, "txns": 1, "share_pct": 10.0,
    })
    return [
        build_category_bar(df), build_category_share_bar(df), build_monthly_trend_bar(df),
        build_daily_spend_bar(df), build_top_merchants_bar(df),
    ]


def test_a_category_has_the_same_colour_in_every_chart():
    # The charts receive the categories in different orders.
    one_way = _spending_charts(["Food & Drink", "Transport", "Utilities"])
    other_way = _spending_charts(["Utilities", "Food & Drink", "Transport"])
    expected = _colours(one_way[0])
    assert len(set(expected.values())) == 3
    for fig in one_way + other_way:
        assert _colours(fig) == expected


def test_every_category_has_a_colour_of_its_own(loaded_db):
    categories = [c for c in load_category_names(loaded_db) if c != "Income"]
    colours = _colours(build_category_bar(pd.DataFrame({"category": categories, "spent": 10.0})))
    assert set(colours) == set(categories)
    assert len(set(colours.values())) == len(categories)


def test_months_are_shown_by_name_and_in_order():
    df = pd.DataFrame({
        "month": ["2025-02", "2025-01"], "category": ["Transport", "Food & Drink"],
        "spent": [10.0, 20.0], "amount": [-10.0, -20.0],
    })
    for fig in (build_monthly_trend_bar(df), build_income_vs_spend_bar(df)):
        # A date axis would label a single month "00:00:00 Jan 1, 2025".
        assert fig.layout.xaxis.type == "category"
        assert fig.layout.xaxis.categoryorder == "category ascending"


# ── In words, for screen readers ──────────────────────────────────────────────

def test_a_chart_says_what_its_bars_show():
    df = pd.DataFrame({"category": ["Utilities", "Transport"], "spent": [145.0, 32.7], "share_pct": [81.6, 18.4]})
    assert build_category_bar(df).layout.meta == "Spend by Category: Utilities SGD 145; Transport SGD 33."
    assert build_category_share_bar(df).layout.meta == "Category Share of Total Spend: Utilities 81.6%; Transport 18.4%."


def test_the_parts_of_a_day_are_added_up():
    df = pd.DataFrame({"day": [2, 2, 3], "category": ["Transport", "Utilities", "Transport"], "spent": [10.0, 5.0, 1200.0]})
    assert build_daily_spend_bar(df).layout.meta == "Daily Spending: day 2 SGD 15; day 3 SGD 1,200."


def test_a_month_without_income_says_so():
    df = pd.DataFrame({"month": ["2025-01", "2025-01", "2025-02"], "amount": [3500.0, -548.0, -40.0]})
    assert build_income_vs_spend_bar(df).layout.meta == (
        "Income vs Spend by Month: 2025-01 income SGD 3,500, spend SGD 548; 2025-02 income SGD 0, spend SGD 40."
    )


def test_budgets_are_named_with_their_limit():
    df = pd.DataFrame({"category": ["Transport", "Utilities"], "spent": [33.0, 145.0], "monthly_limit": [50.0, 0.0]})
    assert build_budget_vs_actual_chart(df).layout.meta == (
        "Budget vs Actual Spend (SGD): Utilities SGD 145, no limit set; Transport SGD 33 of SGD 50."
    )


def test_the_running_total_says_where_it_ends():
    df = pd.DataFrame({"transaction_date": pd.to_datetime(["2025-01-02", "2025-01-15"]), "cumulative_spend": [45.3, 298.45]})
    assert build_cumulative_spend_chart(df).layout.meta == "Running Spend Total (SGD): SGD 298 by 2025-01-15."


def test_a_long_list_is_cut_short():
    df = pd.DataFrame({"month": [f"M{i:03}" for i in range(120)], "amount": -1.0})
    words = build_income_vs_spend_bar(df).layout.meta
    assert words.count(";") == 31
    assert words.endswith("M030 income SGD 0, spend SGD 1; and 89 more.")


def test_a_chart_without_data_says_so():
    assert build_category_bar(pd.DataFrame()).layout.meta == "No expense data for selected filters."
    assert build_budget_vs_actual_chart(pd.DataFrame()).layout.meta == "No budget data available"
    assert build_cumulative_spend_chart(pd.DataFrame()).layout.meta == "No data for cumulative spend"
