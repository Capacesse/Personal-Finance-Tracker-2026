"""
dashboard/style.py
==================
Corrections to Streamlit's own look, so that everyone can read the page.
Checked in e2e/tests/08-accessibility.spec.ts.
"""

import streamlit as st

_STYLE = """
<style>
/* A value that does not fit is cut off: "SGD 3,501…". Smaller text that may
   continue on a second line keeps every digit on screen. */
[data-testid="stMetric"] [data-testid="stMetricValue"] { font-size: 1.75rem; }
[data-testid="stMetric"] [data-testid="stMetricValue"] * { white-space: normal; }

/* The grey of small text and of the charts is too pale for people with weak
   eyesight. The contrast should be at least 4.5 to 1, and it is about 3.8.
   Taking over the colour of the other text works in light and dark mode. */
[data-testid="stCaptionContainer"] { color: inherit !important; opacity: 0.8; }
[data-testid="stPlotlyChart"] :is(.xtick, .ytick, .g-xtitle, .g-ytitle, .bars, .legend) text {
    fill: currentColor !important;
}
</style>
"""


def apply_style() -> None:
    st.html(_STYLE)
