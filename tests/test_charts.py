"""
Charts: colours and axes.

The numbers behind the charts are tested in test_dashboard_data.py. Whether
labels fit on screen needs a real browser: see e2e/tests/01-dashboard.spec.ts.
"""

import pandas as pd

from dashboard.charts import (
    build_category_bar,
    build_category_share_bar,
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
