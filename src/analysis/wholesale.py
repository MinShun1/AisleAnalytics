"""International wholesale: customer-level helpers for the dashboard.

Complements ``descriptive.py`` (which reproduces the notebook) with the
drill-down and concentration views. Input is the de-duplicated International
view from ``src.data.views.international_view``.

Currency: the source file does not state a currency, so amounts are shown
without a currency symbol.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import INTL_SIZE_ORDER


def customer_kpis(intl: pd.DataFrame) -> dict[str, float]:
    gross = intl["gross_amt"].sum()
    customers = intl["customer"].nunique()
    active_months = intl.groupby("customer")["month"].nunique() if len(intl) else pd.Series(dtype=int)
    return {
        "gross_amount": float(gross),
        "pieces": float(intl["pcs"].sum()),
        "customers": int(customers),
        "records": len(intl),
        "gross_per_customer": gross / customers if customers else np.nan,
        "gross_per_piece": gross / intl["pcs"].sum() if intl["pcs"].sum() else np.nan,
        "repeat_customers": int((active_months >= 2).sum()),
        "repeat_share": float((active_months >= 2).mean()) if customers else np.nan,
        "styles": int(intl["style"].nunique()),
    }


def concentration_curve(intl: pd.DataFrame) -> pd.DataFrame:
    """Customers ranked by gross amount with cumulative share (one axis)."""
    s = intl.groupby("customer")["gross_amt"].sum().sort_values(ascending=False)
    s = s[s > 0]
    if s.empty:
        return pd.DataFrame(columns=["rank", "customer", "gross_amount", "customer_pct", "cum_share"])
    out = pd.DataFrame({"customer": s.index, "gross_amount": s.values})
    out["rank"] = np.arange(1, len(out) + 1)
    out["customer_pct"] = out["rank"] / len(out)
    out["cum_share"] = out["gross_amount"].cumsum() / out["gross_amount"].sum()
    return out


def customer_table(intl: pd.DataFrame) -> pd.DataFrame:
    """One row per customer for the explorer table."""
    if intl.empty:
        return pd.DataFrame()
    out = (
        intl.groupby("customer")
        .agg(gross_amount=("gross_amt", "sum"), pieces=("pcs", "sum"), records=("customer", "size"),
             styles=("style", "nunique"), active_months=("month", "nunique"),
             first_purchase=("date", "min"), last_purchase=("date", "max"))
        .reset_index()
        .sort_values("gross_amount", ascending=False)
        .reset_index(drop=True)
    )
    total = out["gross_amount"].sum()
    out["share"] = out["gross_amount"] / total if total else np.nan
    out["rank"] = np.arange(1, len(out) + 1)
    out["avg_rate"] = out["gross_amount"] / out["pieces"].replace(0, np.nan)
    return out


def customer_detail(intl: pd.DataFrame, customer: str) -> dict[str, pd.DataFrame]:
    """Monthly trend, top styles and size mix for one customer."""
    c = intl[intl["customer"] == customer]
    monthly = (c.groupby("month").agg(gross_amount=("gross_amt", "sum"), pieces=("pcs", "sum"),
                                      records=("customer", "size")).reset_index())
    styles = (c.groupby("style").agg(gross_amount=("gross_amt", "sum"), pieces=("pcs", "sum"))
              .reset_index().sort_values("gross_amount", ascending=False))
    return {"monthly": monthly, "styles": styles, "sizes": pieces_by_size(c)}


def pieces_by_size(intl: pd.DataFrame) -> pd.DataFrame:
    """Pieces per size label, in garment-size order."""
    out = intl.groupby("size", dropna=False).agg(pieces=("pcs", "sum")).reset_index()
    out["size"] = out["size"].astype("object").fillna("Missing")
    rank = {s: i for i, s in enumerate(INTL_SIZE_ORDER)}
    return out.sort_values("size", key=lambda s: s.map(rank).fillna(99)).reset_index(drop=True)
