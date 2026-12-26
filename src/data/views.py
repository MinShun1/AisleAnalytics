"""Presentation-layer views for the dashboard.

The processed DataFrames reproduce the notebook exactly (raw Amazon column
names, raw spellings). The dashboard needs tidy names, normalised labels and
a few derived keys. This module builds those *views* without touching the
reproduction frames, so the notebook reconciliation stays valid.

Every derivation here is deterministic and documented on the Data Quality &
Methodology page.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import (
    DISPLAY_STATE_MAPPING,
    INTL_SIZE_GROUPS,
    LOST_OUTCOMES,
    OUTCOME_BY_STATUS,
    TRACKED_OUTCOMES,
)

AMAZON_RENAME = {
    "Order ID": "order_id",
    "Date": "date",
    "Status": "status",
    "Fulfilment": "fulfilment",
    "Sales Channel ": "sales_channel",
    "ship-service-level": "service_level",
    "Style": "style",
    "sku": "sku",
    "Category": "category",
    "Size": "size",
    "ASIN": "asin",
    "Courier Status": "courier_status",
    "Qty": "qty",
    "Amount": "amount",
    "ship-city": "city",
    "ship-state": "state",
    "ship-postal-code": "postal_code",
    "promotion-ids": "promotion_ids",
    "B2B": "b2b",
}


def _title(s: pd.Series) -> pd.Series:
    """Title-case labels while keeping '&' and 'And' readable."""
    return s.astype("string").str.strip().str.title().str.replace(" And ", " and ", regex=False)


def normalise_state(state: pd.Series) -> pd.Series:
    """Map spelling variants/codes to one name per state, then title-case.
    Missing states become 'Unknown'."""
    clean = state.astype("string").str.strip().str.upper().replace(DISPLAY_STATE_MAPPING)
    return _title(clean).replace({"Apo (Army Post Office)": "APO (Army Post Office)"}).fillna("Unknown")


def amazon_view(amazon: pd.DataFrame) -> pd.DataFrame:
    """Tidy one-row-per-order-line view of the Amazon report.

    Adds: business ``outcome`` (see config.OUTCOME_BY_STATUS), retained
    ``net_amount``, flags, normalised geography and calendar keys.
    """
    cols = [c for c in AMAZON_RENAME if c in amazon.columns]
    v = amazon[cols].rename(columns=AMAZON_RENAME).copy()

    v["date"] = pd.to_datetime(v["date"], errors="coerce")
    v = v.dropna(subset=["date"])
    v["amount"] = pd.to_numeric(v["amount"], errors="coerce").astype(float)
    v["qty"] = pd.to_numeric(v["qty"], errors="coerce").fillna(0).astype(int)

    v["status"] = v["status"].astype("string").str.strip()
    v["outcome"] = v["status"].map(OUTCOME_BY_STATUS).fillna("Other")
    v["is_cancelled"] = v["outcome"].eq("Cancelled")
    v["is_returned"] = v["outcome"].eq("Returned")
    v["is_tracked"] = v["outcome"].isin(TRACKED_OUTCOMES)
    v["is_retained"] = ~v["outcome"].isin(LOST_OUTCOMES)
    # Retained value: 0 on lost lines; a missing Amount stays missing (never imputed).
    v["net_amount"] = v["amount"].where(v["is_retained"], 0.0)
    v["net_qty"] = v["qty"].where(v["is_retained"], 0)

    v["category"] = _title(v["category"]).fillna("Unknown")
    v["size"] = v["size"].astype("string").str.strip().fillna("Unknown")
    v["style"] = v["style"].astype("string").str.strip()
    v["sku"] = v["sku"].astype("string").str.strip().str.upper()
    v["state"] = normalise_state(v["state"])
    v["city"] = _title(v["city"]).fillna("Unknown")
    v["sales_channel"] = v["sales_channel"].astype("string").str.strip()
    v["service_level"] = v["service_level"].astype("string").str.strip()
    v["fulfilment"] = v["fulfilment"].astype("string").str.strip()
    v["customer_type"] = np.where(v["b2b"].astype(bool), "B2B", "B2C")
    v["has_promotion"] = v["promotion_ids"].notna() & v["promotion_ids"].astype("string").str.len().gt(0)
    v["promotion"] = np.where(v["has_promotion"], "With promotion", "No promotion")

    v["month"] = v["date"].dt.to_period("M").dt.to_timestamp()
    v["week"] = v["date"] - pd.to_timedelta(v["date"].dt.dayofweek, unit="D")
    v["weekday"] = v["date"].dt.dayofweek
    # Integer order key: distinct-order counts on ints are much faster than on strings.
    v["order_code"] = pd.factorize(v["order_id"])[0].astype("int64")
    # Low-cardinality labels as categoricals: faster filtering and grouping.
    for col in ["status", "outcome", "fulfilment", "sales_channel", "service_level", "category",
                "size", "state", "customer_type", "promotion", "courier_status"]:
        v[col] = v[col].astype("category")
    return v.drop(columns=["promotion_ids"]).reset_index(drop=True)


def international_view(intl: pd.DataFrame) -> pd.DataFrame:
    """De-duplicated International table with month and size-group keys."""
    v = intl.copy()
    v["month"] = v["date"].dt.to_period("M").dt.to_timestamp()
    v["size_group"] = v["size"].map(INTL_SIZE_GROUPS).fillna("Other")
    return v


def inventory_by_sku(product: pd.DataFrame) -> pd.DataFrame:
    """Stock per standardised SKU. Four SKUs appear twice with different
    attributes; their stock is summed and flagged (``duplicate_rows``)."""
    p = product.dropna(subset=["sku_standardized"])
    out = (
        p.groupby("sku_standardized")
        .agg(stock=("stock", "sum"), inventory_rows=("stock", "size"),
             inv_category=("category", "first"), inv_color=("color", "first"))
        .reset_index()
        .rename(columns={"sku_standardized": "sku"})
    )
    out["duplicate_rows"] = out["inventory_rows"] > 1
    return out
