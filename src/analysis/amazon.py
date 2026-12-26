"""Amazon.in business metrics for the dashboard (KPI engine).

All functions take the tidy view from ``src.data.views.amazon_view`` (already
filtered by the caller) and return plain numbers or DataFrames. They never
mutate their input.

KPI definitions (also shown on the Data Quality & Methodology page)
-----------------------------------------------------------------
gross_value      Sum of Amount over all order lines (missing Amount excluded).
net_value        Sum of Amount over *retained* lines, i.e. not Cancelled,
                 Returned or Lost / damaged. An upper bound: returns of
                 Amazon-fulfilled orders are not in the report.
orders           Distinct Order IDs.
units            Quantity on retained lines.
aov              net_value / retained orders.
cancel_rate      Cancelled orders / orders.
return_rate      Returned orders / tracked orders. Tracked = shipped orders with
                 delivery tracking (Delivered, In transit, Returned, Lost /
                 damaged). Only Merchant-fulfilled orders are tracked; counting
                 the untracked ones as "not returned" would understate returns.
value_lost_pct   1 - net_value / gross_value. A lower bound: many cancelled
                 lines carry no Amount.

Every order carries exactly one status, fulfilment type, date and state, so
order-level outcomes are unambiguous. For line-level dimensions (category,
size, style, SKU) an order with lines in two groups counts once in each.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.analysis.inference import wilson_interval
from src.config import OUTCOME_ORDER, PARTIAL_DAY_THRESHOLD, WEEKDAYS

METRIC_LABELS = {
    "net_value": "Net order value",
    "gross_value": "Gross order value",
    "orders": "Orders",
    "units": "Units sold",
    "aov": "Average order value",
    "cancel_rate": "Cancellation rate",
    "return_rate": "Return rate",
}
SHORT_LABELS = {"net_value": "Net value", "gross_value": "Gross value", "orders": "Orders",
                "units": "Units", "aov": "AOV", "cancel_rate": "Cancel rate", "return_rate": "Return rate"}
CURRENCY_METRICS = {"net_value", "gross_value", "aov"}
RATE_METRICS = {"cancel_rate", "return_rate"}
# Metrics that grow with the length of the period: compared per full day.
ADDITIVE_METRICS = {"net_value", "gross_value", "orders", "units"}


# ---------------------------------------------------------------------------
# Periods
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Period:
    start: pd.Timestamp
    end: pd.Timestamp       # inclusive

    @property
    def days(self) -> int:
        return int((self.end - self.start).days) + 1

    def label(self) -> str:
        if self.start == self.end:
            return f"{self.start:%d %b %Y}"
        same_year = self.start.year == self.end.year
        return f"{self.start:%d %b}{'' if same_year else f' {self.start:%Y}'} – {self.end:%d %b %Y}"


def slice_period(df: pd.DataFrame, period: Period) -> pd.DataFrame:
    return df[(df["date"] >= period.start) & (df["date"] <= period.end)]


def partial_edge_days(view: pd.DataFrame, threshold: float = PARTIAL_DAY_THRESHOLD) -> frozenset:
    """Truncated days at either end of the data: edge days whose order count is
    below ``threshold`` x the median day. Interior dips are real, not partial."""
    orders = view.groupby("date")[_order_key(view).name].nunique().sort_index()
    if len(orders) < 7:
        return frozenset()
    low = orders < threshold * orders.median()
    partial = set()
    for days in (orders.index, orders.index[::-1]):
        for day in days:
            if not low[day]:
                break
            partial.add(day)
    return frozenset(partial)


def full_days(period: Period, partial_days: frozenset = frozenset()) -> int:
    return period.days - sum(period.start <= d <= period.end for d in partial_days)


def previous_period(period: Period, first_full_day: pd.Timestamp,
                    data_end: pd.Timestamp | None = None) -> Period | None:
    """The period to compare with: the previous calendar month for a calendar
    month (or month-to-date up to the end of the data), otherwise the
    equal-length period immediately before. None when complete data does not
    cover it, because a partial comparison would mislead."""
    month_end = period.start + pd.offsets.MonthEnd(0)
    if period.start.day == 1 and period.end in (month_end, data_end) and period.end <= month_end:
        prev = Period(period.start - pd.DateOffset(months=1), period.start - pd.Timedelta(days=1))
    else:
        prev = Period(period.start - pd.Timedelta(days=period.days), period.start - pd.Timedelta(days=1))
    return prev if prev.start >= first_full_day else None


# ---------------------------------------------------------------------------
# Headline KPIs
# ---------------------------------------------------------------------------
def _nunique_where(ids: pd.Series, mask: pd.Series) -> int:
    return int(ids[mask].nunique())


def _order_key(df: pd.DataFrame) -> pd.Series:
    """Integer order key when available (fast), else the Order ID."""
    return df["order_code"] if "order_code" in df.columns else df["order_id"]


def kpis(df: pd.DataFrame) -> dict[str, float]:
    """Headline KPIs for a (filtered) slice. Safe on empty input."""
    ids = _order_key(df)
    orders = int(ids.nunique())
    cancelled = _nunique_where(ids, df["is_cancelled"])
    tracked = _nunique_where(ids, df["is_tracked"])
    returned = _nunique_where(ids, df["is_returned"])
    retained = _nunique_where(ids, df["is_retained"])
    gross = float(df["amount"].sum()) if len(df) else 0.0
    net = float(df["net_amount"].sum()) if len(df) else 0.0
    return {
        "lines": len(df),
        "orders": orders,
        "cancelled_orders": cancelled,
        "tracked_orders": tracked,
        "returned_orders": returned,
        "retained_orders": retained,
        "units": int(df["net_qty"].sum()) if len(df) else 0,
        "gross_value": gross,
        "net_value": net,
        "aov": net / retained if retained else np.nan,
        "cancel_rate": cancelled / orders if orders else np.nan,
        "return_rate": returned / tracked if tracked else np.nan,
        "value_lost_pct": 1 - net / gross if gross else np.nan,
        "missing_amount_lines": int(df["amount"].isna().sum()),
        "skus": int(df["sku"].nunique()),
        "styles": int(df["style"].nunique()),
    }


def pct_change(current: float, previous: float | None) -> float:
    if previous is None or previous == 0 or pd.isna(previous) or pd.isna(current):
        return np.nan
    return (current - previous) / abs(previous)


@dataclass(frozen=True)
class Comparison:
    """Selected period vs the previous one. ``changes`` holds the change in the
    daily average (additive metrics), the relative change (AOV) or the
    difference as a fraction (rates)."""
    period: Period
    previous: dict
    changes: dict
    days: int
    previous_days: int


def compare(dims: pd.DataFrame, period: Period, first_full_day: pd.Timestamp,
            data_end: pd.Timestamp, partial_days: frozenset = frozenset()) -> Comparison | None:
    """Compare ``period`` with ``previous_period`` on full days only, per day,
    so months of different length and truncated days do not distort it.
    ``dims`` is the view with every non-date filter applied."""
    prev = previous_period(period, first_full_day, data_end)
    days = full_days(period, partial_days)
    if prev is None or days == 0:
        return None
    cur_df = slice_period(dims, period)
    cur_df = cur_df[~cur_df["date"].isin(partial_days)]
    prev_df = slice_period(dims, prev)
    if cur_df.empty or prev_df.empty:
        return None
    k, kp = kpis(cur_df), kpis(prev_df)
    changes = {}
    for m in METRIC_LABELS:
        if m in ADDITIVE_METRICS:
            changes[m] = pct_change(k[m] / days, kp[m] / prev.days)
        elif m in RATE_METRICS:
            changes[m] = k[m] - kp[m]
        else:
            changes[m] = pct_change(k[m], kp[m])
    return Comparison(prev, kp, changes, days, prev.days)


# ---------------------------------------------------------------------------
# Grouped metrics (shared by trends, segments, rankings)
# ---------------------------------------------------------------------------
def metrics_by(df: pd.DataFrame, by: str | list[str], ci: bool = False) -> pd.DataFrame:
    """All KPIs per group. ``by`` may be any column(s) of the view."""
    keys = [by] if isinstance(by, str) else list(by)
    cols = keys + ["lines", "orders", "units", "gross_value", "net_value", "cancelled_orders",
                   "tracked_orders", "returned_orders", "retained_orders", "aov",
                   "cancel_rate", "return_rate", "net_share"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    ids = _order_key(df)
    work = df[keys + ["amount", "net_amount", "net_qty"]].assign(
        _id=ids,
        _cancelled=ids.where(df["is_cancelled"]),
        _tracked=ids.where(df["is_tracked"]),
        _returned=ids.where(df["is_returned"]),
        _retained=ids.where(df["is_retained"]),
    )
    out = (
        work.groupby(keys, dropna=False, observed=True)
        .agg(lines=("_id", "size"), orders=("_id", "nunique"), units=("net_qty", "sum"),
             gross_value=("amount", "sum"), net_value=("net_amount", "sum"),
             cancelled_orders=("_cancelled", "nunique"), tracked_orders=("_tracked", "nunique"),
             returned_orders=("_returned", "nunique"), retained_orders=("_retained", "nunique"))
        .reset_index()
    )
    for k in keys:   # plain labels downstream (charts, joins, exports)
        if isinstance(out[k].dtype, pd.CategoricalDtype):
            out[k] = out[k].astype(str)
    out["aov"] = out["net_value"] / out["retained_orders"].replace(0, np.nan)
    out["cancel_rate"] = out["cancelled_orders"] / out["orders"].replace(0, np.nan)
    out["return_rate"] = out["returned_orders"] / out["tracked_orders"].replace(0, np.nan)
    total_net = out["net_value"].sum()
    out["net_share"] = out["net_value"] / total_net if total_net else np.nan
    if ci:
        out["cancel_ci_low"], out["cancel_ci_high"] = wilson_interval(out["cancelled_orders"], out["orders"])
        out["return_ci_low"], out["return_ci_high"] = wilson_interval(out["returned_orders"],
                                                                      out["tracked_orders"])
    return out


# ---------------------------------------------------------------------------
# Trends
# ---------------------------------------------------------------------------
FREQ_KEY = {"Daily": "date", "Weekly": "week", "Monthly": "month"}


def _period_length(key: str, start: pd.Timestamp) -> int:
    if key == "date":
        return 1
    if key == "week":
        return 7
    return int(start.days_in_month)


def trend(df: pd.DataFrame, freq: str, window: Period,
          partial_days: frozenset = frozenset()) -> pd.DataFrame:
    """KPIs per day/week/month. ``covered_days`` counts the full days of each
    bucket inside the window and ``partial`` flags buckets that miss some."""
    key = FREQ_KEY[freq]
    out = metrics_by(df, key).rename(columns={key: "period"})
    if out.empty:
        return out.assign(partial=pd.Series(dtype=bool), covered_days=pd.Series(dtype=int))
    out = out.sort_values("period").reset_index(drop=True)
    covered = []
    for start in out["period"]:
        length = _period_length(key, start)
        end = start + pd.Timedelta(days=length - 1)
        bucket = Period(max(start, window.start), min(end, window.end))
        covered.append(full_days(bucket, partial_days))
    out["covered_days"] = covered
    out["partial"] = [c < _period_length(key, s) for c, s in zip(covered, out["period"], strict=True)]
    return out


def monthly_per_day(df: pd.DataFrame, window: Period,
                    partial_days: frozenset = frozenset()) -> pd.DataFrame:
    """Monthly trend plus net value and orders per *full* day, the fair way to
    compare months that the data covers only in part."""
    out = trend(df, "Monthly", window, partial_days)
    if out.empty:
        return out.assign(net_per_day=pd.Series(dtype=float), orders_per_day=pd.Series(dtype=float))
    complete = metrics_by(df[~df["date"].isin(partial_days)], "month").set_index("month")
    days = out["covered_days"].replace(0, np.nan)
    out["net_per_day"] = out["period"].map(complete["net_value"]).astype(float) / days
    out["orders_per_day"] = out["period"].map(complete["orders"]).astype(float) / days
    return out


def daily_series(df: pd.DataFrame, metric: str, window: Period,
                 daily: pd.DataFrame | None = None) -> pd.Series:
    """Daily metric over every calendar day of the window (zeros for days
    without orders, NaN for undefined ratios) — used for sparklines.
    Pass a precomputed ``metrics_by(df, "date")`` as ``daily`` to reuse it."""
    days = pd.date_range(window.start, window.end, freq="D")
    if daily is None:
        daily = metrics_by(df, "date") if len(df) else pd.DataFrame(columns=["date"])
    t = daily.set_index("date") if len(daily) else pd.DataFrame(index=days)
    s = t[metric] if metric in t else pd.Series(index=days, dtype=float)
    s = s.reindex(days)
    if metric not in RATE_METRICS and metric != "aov":
        s = s.fillna(0)
    return s


def rolling_rate(df: pd.DataFrame, numerator: str, denominator: str, by: str | None = None,
                 window: int = 7) -> pd.DataFrame:
    """Trailing ``window``-day rate (sum of numerator / sum of denominator),
    optionally per group. Ratio of sums, not a mean of daily ratios."""
    keys = ["date"] + ([by] if by else [])
    t = metrics_by(df, keys)
    if t.empty:
        return t
    frames = []
    for grp, g in (t.groupby(by) if by else [(None, t)]):
        g = g.set_index("date").sort_index()
        full = pd.date_range(g.index.min(), g.index.max(), freq="D")
        g = g.reindex(full)
        num = g[numerator].fillna(0).rolling(window, min_periods=window).sum()
        den = g[denominator].fillna(0).rolling(window, min_periods=window).sum()
        frame = pd.DataFrame({"date": full, "rate": (num / den.replace(0, np.nan)).values,
                              "denominator": den.values})
        if by:
            frame[by] = grp
        frames.append(frame)
    return pd.concat(frames, ignore_index=True).dropna(subset=["rate"])


def weekday_profile(df: pd.DataFrame, partial_days: frozenset = frozenset()) -> pd.DataFrame:
    """Average per calendar day of each weekday. Averages avoid bias from
    unequal weekday counts; partial export days are left out."""
    daily = metrics_by(df[~df["date"].isin(partial_days)], "date")
    if daily.empty:
        return pd.DataFrame(columns=["weekday", "weekday_name", "days", "net_value", "orders"])
    daily["weekday"] = daily["date"].dt.dayofweek
    out = (daily.groupby("weekday")
           .agg(days=("date", "size"), net_value=("net_value", "mean"), orders=("orders", "mean"))
           .reindex(range(7)).reset_index())
    out["weekday_name"] = [WEEKDAYS[i] for i in out["weekday"]]
    return out.dropna(subset=["days"])


# ---------------------------------------------------------------------------
# Outcomes
# ---------------------------------------------------------------------------
def outcome_mix(df: pd.DataFrame) -> pd.DataFrame:
    """Orders and value per business outcome, in a fixed order."""
    out = metrics_by(df, "outcome")
    if out.empty:
        return out
    total_orders = out["orders"].sum()
    out["order_share"] = out["orders"] / total_orders if total_orders else np.nan
    order = {o: i for i, o in enumerate(OUTCOME_ORDER)}
    return out.sort_values("outcome", key=lambda s: s.map(order).fillna(99)).reset_index(drop=True)


def status_table(df: pd.DataFrame) -> pd.DataFrame:
    """Raw status → outcome mapping with counts (transparency)."""
    if df.empty:
        return pd.DataFrame(columns=["status", "outcome", "orders", "lines"])
    out = (df.groupby(["status", "outcome"], observed=True)
           .agg(orders=("order_id", "nunique"), lines=("order_id", "size"))
           .reset_index().sort_values("orders", ascending=False))
    out[["status", "outcome"]] = out[["status", "outcome"]].astype(str)
    return out


# ---------------------------------------------------------------------------
# Concentration & products
# ---------------------------------------------------------------------------
def concentration_curve(df: pd.DataFrame, by: str = "sku") -> pd.DataFrame:
    """Items ranked by net value with cumulative share — a single-axis Pareto."""
    s = df.groupby(by)["net_amount"].sum()
    s = s[s > 0].sort_values(ascending=False)
    if s.empty:
        return pd.DataFrame(columns=["rank", "item", "value", "item_pct", "cum_share"])
    out = pd.DataFrame({"item": s.index, "value": s.values})
    out["rank"] = np.arange(1, len(out) + 1)
    out["item_pct"] = out["rank"] / len(out)
    out["cum_share"] = out["value"].cumsum() / out["value"].sum()
    return out


def items_for_share(curve: pd.DataFrame, share: float = 0.8) -> tuple[int, float]:
    """How many items (and what fraction of items) reach ``share`` of value."""
    if curve.empty:
        return 0, np.nan
    n = int((curve["cum_share"] < share).sum()) + 1
    n = min(n, len(curve))
    return n, n / len(curve)


def style_leaderboard(df: pd.DataFrame) -> pd.DataFrame:
    """One row per style with KPIs, its category and number of SKUs sold."""
    if df.empty:
        return pd.DataFrame()
    base = metrics_by(df, "style")
    attrs = df.groupby("style", observed=True).agg(category=("category", "first"),
                                                   skus=("sku", "nunique")).reset_index()
    attrs["category"] = attrs["category"].astype(str)
    out = base.merge(attrs, on="style", how="left")
    out = out.sort_values("net_value", ascending=False).reset_index(drop=True)
    out["rank"] = np.arange(1, len(out) + 1)
    return out


def size_curve(df: pd.DataFrame, sizes: list[str], min_units: int = 100) -> pd.DataFrame:
    """Share of retained units by size within each category (rows sum to 1),
    largest category first. Categories under ``min_units`` are left out: a
    share of a handful of units says nothing about demand."""
    if df.empty:
        return pd.DataFrame()
    t = df.pivot_table(index="category", columns="size", values="net_qty", aggfunc="sum",
                       fill_value=0, observed=True)
    t.columns = t.columns.astype(str)
    t.index = t.index.astype(str)
    t = t[[s for s in sizes if s in t.columns] + [c for c in t.columns if c not in sizes]]
    totals = t.sum(axis=1)
    totals = totals[totals >= min_units].sort_values(ascending=False)
    t = t.loc[totals.index]
    return t.div(totals, axis=0).loc[totals.index]


def stock_coverage(df: pd.DataFrame, inventory: pd.DataFrame, window: Period,
                   low_cover_days: int = 14) -> pd.DataFrame:
    """EXPLORATORY: retained units per SKU in the window vs the inventory
    snapshot (date unknown). Days of cover = stock / average daily units."""
    if df.empty:
        return pd.DataFrame()
    sold = (df.groupby("sku")
            .agg(style=("style", "first"), category=("category", "first"),
                 units=("net_qty", "sum"), net_value=("net_amount", "sum"),
                 orders=("order_code" if "order_code" in df else "order_id", "nunique"))
            .reset_index())
    sold["category"] = sold["category"].astype(str)
    out = sold.merge(inventory[["sku", "stock", "duplicate_rows"]], on="sku", how="left")
    out["daily_units"] = out["units"] / window.days
    out["days_of_cover"] = out["stock"] / out["daily_units"].replace(0, np.nan)
    conditions = [
        out["stock"].isna(),
        out["stock"].eq(0) & out["units"].gt(0),
        out["days_of_cover"].lt(low_cover_days),
        out["units"].eq(0),
    ]
    labels = ["Not in snapshot", "Selling, zero stock", f"Under {low_cover_days} days cover",
              "Only cancelled / returned"]
    out["coverage_flag"] = np.select(conditions, labels, default="Covered")
    return out.sort_values("units", ascending=False).reset_index(drop=True)


def unsold_inventory(df: pd.DataFrame, inventory: pd.DataFrame) -> pd.DataFrame:
    """Inventory SKUs with stock but no Amazon order line in the slice."""
    sold = set(df["sku"].dropna())
    inv = inventory[(inventory["stock"] > 0) & (~inventory["sku"].isin(sold))]
    return inv.sort_values("stock", ascending=False)
