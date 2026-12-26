"""
dashboard/tables.py
===================
Interactive data tables for the dashboard.
Receives DataFrames with the sidebar's filters already applied. Only the
search in the log is done here.
"""

import sqlite3

import pandas as pd
import streamlit as st
from dashboard.data import load_all_transactions, update_merchant_category
from dashboard.editing import editable_table, edits_saved, just_saved

_LOG_COLS = {
    "transaction_date": "Date",
    "amount":           "Amount (SGD)",
    "transaction_code": "Code",
    "merchant":         "Merchant",
    "category":         "Category",
    "description":      "Description",
}

@st.cache_data(show_spinner=False)
def _convert_df_to_csv(df: pd.DataFrame) -> bytes:
    """Caches the CSV conversion to prevent re-computing on every UI interaction."""
    return df.to_csv(index=False).encode('utf-8')


def render_transaction_log(df: pd.DataFrame, valid_categories: list[str], db_path: str) -> None:
    """
    A searchable, sortable and interactive table of all transactions. Includes export.
    """
    with st.expander("📋 Full Transaction Log", expanded=False):
        
        col_search, col_export = st.columns([3, 1])
        with col_search:
            search = st.text_input(
                "Search by merchant or description",
                key="txn_log_search",
                placeholder="e.g. Grab, Spotify…",
                label_visibility="collapsed"
            )
            
        display = df.set_index("transaction_id").sort_values("transaction_date", ascending=False)
        if search:
            # regex=False: characters such as ( and * are searched for as typed
            mask = (
                display["merchant"].str.contains(search, case=False, na=False, regex=False)
                | display["description"].str.contains(search, case=False, na=False, regex=False)
            )
            display = display[mask]

        formatted_display = display.assign(
            transaction_date=display['transaction_date'].dt.strftime('%Y-%m-%d')
            if hasattr(display['transaction_date'], 'dt')
            else display['transaction_date'].astype(str).str[:10]
        )[list(_LOG_COLS.keys())].rename(columns=_LOG_COLS)

        with col_export:
            csv_data = _convert_df_to_csv(formatted_display)
            st.download_button(
                label="📥 Export to CSV",
                data=csv_data,
                file_name="filtered_transactions.csv",
                mime="text/csv",
                width="stretch"
            )

        # This line also keeps the table's own buttons, which appear just above
        # it, away from the export button.
        st.caption(f"{len(display):,} rows shown")

        # Inline editor
        edits = editable_table(
            "txn_log",
            formatted_display,
            "Category",
            width="stretch",
            height=420,
            disabled=["Date", "Amount (SGD)", "Code", "Merchant", "Description"], # Lock disabled columns
            column_config={
                "Category": st.column_config.SelectboxColumn(
                    "Category",
                    options=valid_categories,
                    required=True
                )
            },
        )

        if just_saved("txn_log"):
            st.success("✅ Categories successfully updated in the database.")

        if edits:
            hidden = len(set(edits) - set(display.index))
            st.warning(
                f"You have re-categorised {len(edits)} transaction(s)"
                + (f", {hidden} of them not shown in this table." if hidden else ".")
            )
            if st.button("Save Category Updates", type="primary"):
                merchants = load_all_transactions(db_path).set_index("transaction_id")["merchant"]
                try:
                    for transaction_id, category in edits.items():
                        update_merchant_category(db_path, merchants.get(transaction_id), category)
                except sqlite3.Error as error:
                    st.error(f"The categories were not saved ({error}). Please try again.")
                else:
                    edits_saved("txn_log")
                    st.rerun()

def render_uncategorised_review(df_all: pd.DataFrame) -> None:
    """
    Actionable grouped table of uncategorised transactions.
    """
    st.header("🔎 Uncategorised Transactions")
 
    raw_uncat = df_all[df_all["category"] == "Uncategorised"].copy()
 
    if raw_uncat.empty:
        st.success("✅ All transactions are categorised.")
        return
 
    total_amount = raw_uncat["amount"].sum()
    st.warning(
        f"**{len(raw_uncat)} uncategorised transactions** totalling "
        f"SGD {total_amount:,.2f}.  "
        "Choose their category in the transaction log below, or add keywords to "
        "`core/categoriser.py → MERCHANT_CATEGORY_MAP`."
    )
 
    summary = (
        raw_uncat
        .groupby("merchant")
        .agg(Count=("amount", "count"), Total_SGD=("amount", "sum"))
        .reset_index()
        .sort_values("Total_SGD", ascending=True)
    )
    st.dataframe(summary, width="stretch", hide_index=True)
