"""
dashboard/demo.py
=================
On the public demo, every visitor works on their own copy of the sample data.
Otherwise, everyone would see what the others upload and change.

This is switched on with PUBLIC_DEMO = "1", either as an environment variable
or in the secrets of the app on Streamlit Cloud. It must stay off when you use
the app for yourself, because then your data has to be there again tomorrow.
"""

import os
import tempfile
from pathlib import Path

import streamlit as st


def is_public_demo() -> bool:
    return os.environ.get("PUBLIC_DEMO") == "1"


def visitor_database() -> str:
    """The path of this visitor's own database, in a folder of their own."""
    if "demo_folder" not in st.session_state:
        # Streamlit forgets the session state some time after the visitor has
        # left. Python then deletes the folder that belongs to it.
        st.session_state["demo_folder"] = tempfile.TemporaryDirectory(prefix="finance-demo-")
    return str(Path(st.session_state["demo_folder"].name) / "finance.db")
