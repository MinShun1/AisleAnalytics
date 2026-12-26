"""Aisle Analytics — Streamlit entry point.

Run from the project root:
    streamlit run app.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

ASSETS = ROOT / "assets"
st.set_page_config(
    page_title="Aisle Analytics",
    page_icon=str(ASSETS / "logo_mark.svg"),
    layout="wide",
    initial_sidebar_state="auto",      # open on desktops, tucked away on phones
)

from src.config import KAGGLE_URL  # noqa: E402
from src.visualization import components as ui  # noqa: E402
from src.visualization import filters  # noqa: E402
from src.visualization.departments import DEPARTMENTS  # noqa: E402
from src.visualization.store_directory import store_directory  # noqa: E402

ui.inject_css()
filters.keep_alive()   # filter selections persist across pages
st.logo(str(ASSETS / "logo.svg"), icon_image=str(ASSETS / "logo_mark.svg"), size="large")

# Not named "pages/": Streamlit's legacy auto-discovery of that folder can run a
# page without this entry point on a direct URL load (no theme CSS, no shared state).
PAGES = {d: st.Page(ROOT / d.path, title=d.name, default=d.aisle == 1) for d in DEPARTMENTS}
current = st.navigation(list(PAGES.values()), position="hidden")   # the directory below replaces the menu
st.set_page_config(page_title=f"{current.title} · Aisle Analytics")

with st.sidebar:
    st.markdown("<p class='brand-line'>Amazon E-Commerce Intelligence Platform</p>", unsafe_allow_html=True)
    store_directory(PAGES, current)
    st.markdown(
        "<div class='directory-foot'><span class='tagline'>Every Transaction Tells a Story.</span>"
        f"Data: <a href='{KAGGLE_URL}'>Unlock Profits with E-Commerce Sales Data</a> (Kaggle), an Indian apparel "
        "seller's Amazon.in, wholesale, inventory and pricing records, 2021–2022. Independent portfolio project; "
        "not affiliated with Amazon.</div>", unsafe_allow_html=True)

current.run()
