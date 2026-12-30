"""NSE F&O ORB Scanner - Streamlit entry point.

Run:  streamlit run app.py
"""
from __future__ import annotations

import logging

import streamlit as st

from config.settings import TOKEN_ENV_VAR, UI_REFRESH_SECONDS, get_token, load_local_env
from dashboard.components import header_html, messages_html, table_html
from dashboard.styling import CSS
from scheduling.scheduler import ScannerService

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s level=%(levelname)s module=%(name)s msg=%(message)s")

st.set_page_config(page_title="NSE F&O ORB Scanner", page_icon="📈", layout="wide")
load_local_env()


@st.cache_resource(show_spinner=False)
def get_scanner() -> ScannerService:
    service = ScannerService()
    service.start()
    return service


@st.fragment(run_every=UI_REFRESH_SECONDS)
def live_dashboard(service: ScannerService) -> None:
    service.start()  # no-op while the scanner thread is alive
    snapshot = service.snapshot()
    empty = "Scanning…" if snapshot.scanning else "No qualifying signals"
    st.html(header_html(snapshot)
            + messages_html(snapshot.errors, snapshot.notes)
            + table_html(snapshot.rows, empty)
            + '<div class="orb-foot">Times are IST. Data: Upstox. '
              'Information only, not investment advice.</div>')


st.html(CSS)
st.html('<div class="orb-title">NSE F&amp;O ORB SCANNER</div>')

if not get_token():
    st.html(messages_html(
        [f"Market data is not configured: set the {TOKEN_ENV_VAR} environment variable "
         "on the server and restart. No data is shown until then."], []))
    st.html(table_html([], "Waiting for configuration"))
else:
    live_dashboard(get_scanner())
