"""
dashboard/editing.py
====================
An editable table that does not lose unsaved edits.

Streamlit only remembers an edit while the table shows the same rows. After a
search, or when a new category gets a row, it starts again with an empty
memory. So every edit is also stored here, under the label of its row, until
it is saved.
"""

import time

import pandas as pd
import streamlit as st


def editable_table(name: str, df: pd.DataFrame, column: str, **options) -> dict:
    """
    Show df as a table in which the user can edit one column.

    The index of df must hold a label that always belongs to the same row,
    such as the transaction ID. It is not shown.

    Returns all unsaved edits as {row label: new value}, the latest one last.
    They include edits in rows that this table does not show at the moment.
    """
    edits = st.session_state.setdefault(f"{name}_edits", {})
    values = [edits.get(row, saved) for row, saved in df[column].items()]
    shown = df.assign(**{column: pd.Series(values, index=df.index, dtype=df[column].dtype)})

    # The number in the key makes it a new table after every save. Without it,
    # Streamlit would keep applying the edits that were just saved.
    saves = st.session_state.get(f"{name}_saves", 0)
    edited = st.data_editor(
        shown, key=f"{name}_{saves}", hide_index=True, num_rows="fixed", **options
    )

    for row, saved in df[column].items():
        value = edited.at[row, column]
        if value == saved:
            edits.pop(row, None)
        elif value != edits.get(row):
            edits.pop(row, None)  # so that the latest edit comes last
            edits[row] = value
    return edits


def edits_saved(name: str) -> None:
    """Call this once the edits are saved. It forgets them and starts with a new table."""
    st.session_state[f"{name}_edits"] = {}
    st.session_state[f"{name}_saves"] = st.session_state.get(f"{name}_saves", 0) + 1
    st.session_state[f"{name}_saved_at"] = time.time()


def just_saved(name: str) -> bool:
    """
    Was this table saved in the last few seconds?

    The page refreshes more than once after a save. A message that is only
    shown on the first refresh would be wiped by the next one.
    """
    return time.time() - st.session_state.get(f"{name}_saved_at", 0) < 5
