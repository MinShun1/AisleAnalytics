"""Streamlit-cached, read-only access to data and build artifacts.

Pages import data from here only.

* Processed parquet files are used once scripts/build_artifacts.py has created
  them. Until then the preprocessing pipeline runs from the raw Kaggle data in
  Data/1_Raw/.
* Base frames and views are cached with ``st.cache_resource`` (no copy per
  call). **They are shared and must be treated as immutable**: every filter
  or derivation in the app returns a new frame.
* Result bundles from ``scripts/build_artifacts.py`` are optional: pages show
  an explanatory message when one is missing.
"""
from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from src.analysis.amazon import partial_edge_days
from src.data import views
from src.data.loader import check_raw_data, read_raw
from src.data.preprocessing import build_analysis_data
from src.data.validation import try_load_reference
from src.models import artifacts as art

DATASETS = ["amazon", "international", "international_full", "may_2022", "pnl_2021",
            "product", "received_amount", "expense_detail", "warehouse_pricing"]


class DataUnavailableError(RuntimeError):
    """Raised with a user-facing message when no usable data source exists."""


@st.cache_resource(show_spinner="Preparing data from the raw dataset …")
def _pipeline_frames() -> dict[str, pd.DataFrame]:
    data = build_analysis_data(read_raw()).as_dict()
    return {k: v for k, v in data.items() if k in DATASETS}


@st.cache_resource(show_spinner=False)
def dataset(name: str) -> pd.DataFrame:
    """A processed analysis DataFrame (shared — do not mutate)."""
    if name not in DATASETS:
        raise KeyError(f"Unknown dataset '{name}'")
    if art.processed_available([name]):
        try:
            return art.load_processed(name)
        except Exception as exc:  # corrupt/unreadable parquet → fall back to the raw data
            if check_raw_data():
                raise DataUnavailableError(
                    f"Processed file for '{name}' could not be read ({exc}) and the raw "
                    "dataset is not available to rebuild it.") from exc
    elif problems := check_raw_data():
        raise DataUnavailableError(" ".join(problems))
    return _pipeline_frames()[name]


def data_problem() -> str | None:
    """A user-facing message if no data source is available, else None."""
    if art.processed_available(DATASETS):
        return None
    problems = check_raw_data()
    return " ".join(problems) if problems else None


# ---------------------------------------------------------------------------
# Dashboard views (derived once per process)
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner="Preparing the Amazon view …")
def amazon() -> pd.DataFrame:
    """Tidy Amazon order-line view (see src/data/views.py)."""
    return views.amazon_view(dataset("amazon"))


@st.cache_resource(show_spinner=False)
def international() -> pd.DataFrame:
    return views.international_view(dataset("international"))


@st.cache_resource(show_spinner=False)
def inventory_by_sku() -> pd.DataFrame:
    return views.inventory_by_sku(dataset("product"))


@st.cache_resource(show_spinner=False)
def amazon_coverage() -> tuple[pd.Timestamp, pd.Timestamp]:
    a = amazon()
    return a["date"].min(), a["date"].max()


@st.cache_resource(show_spinner=False)
def amazon_partial_days() -> frozenset:
    """Truncated export days at the edges of the Amazon report."""
    return partial_edge_days(amazon())


# ---------------------------------------------------------------------------
# Build artifacts
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner=False)
def results(bundle: str) -> tuple[dict[str, pd.DataFrame], dict[str, Any]] | None:
    if not art.bundle_available(bundle):
        return None
    try:
        return art.load_bundle(bundle)
    except Exception:  # unreadable bundle is treated as "not built"
        return None


@st.cache_resource(show_spinner=False)
def reference() -> dict[str, Any] | None:
    """Notebook reference values, or None if the file is not shipped."""
    return try_load_reference()
