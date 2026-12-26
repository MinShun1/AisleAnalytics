"""Unit tests for the dashboard's KPI engine, views, inference helpers and
exports, on a tiny hand-checkable dataset (no data files needed)."""
import math

import numpy as np
import pandas as pd
import pytest

from src.analysis import amazon as am
from src.analysis import insights
from src.analysis.inference import two_proportion_ztest, wilson_interval
from src.data import views
from src.utils.export import excel_report, sanitize_for_export, to_csv_bytes
from src.visualization import charts, components


def _raw(rows):
    cols = ["Order ID", "Date", "Status", "Fulfilment", "Sales Channel ", "ship-service-level", "Style",
            "sku", "Category", "Size", "ASIN", "Courier Status", "Qty", "Amount", "ship-city", "ship-state",
            "ship-postal-code", "promotion-ids", "B2B"]
    df = pd.DataFrame(rows, columns=["Order ID", "Date", "Status", "Fulfilment", "Category", "Size", "Qty",
                                     "Amount", "ship-state", "promotion-ids", "sku"])
    df["Date"] = pd.to_datetime(df["Date"])
    df["Sales Channel "] = "Amazon.in"
    df["ship-service-level"] = "Standard"
    df["Style"] = df["sku"].str.split("-").str[0]
    df["ASIN"] = "A"
    df["Courier Status"] = "Shipped"
    df["ship-city"] = "CITY"
    df["ship-postal-code"] = 1.0
    df["B2B"] = False
    return df[cols]


@pytest.fixture
def view():
    rows = [
        # order, date, status, fulfil, category, size, qty, amount, state, promo, sku
        ("o1", "2022-04-01", "Shipped - Delivered to Buyer", "Merchant", "kurta", "M", 1, 500.0, "MAHARASHTRA", "P1", "K1-M"),
        ("o1", "2022-04-01", "Shipped - Delivered to Buyer", "Merchant", "Set", "L", 1, 300.0, "MAHARASHTRA", "P1", "S1-L"),
        ("o2", "2022-04-02", "Cancelled", "Merchant", "kurta", "S", 0, np.nan, "RAJSHTHAN", None, "K1-S"),
        ("o3", "2022-04-03", "Shipped", "Amazon", "Set", "M", 2, 1000.0, "RJ", "P2", "S1-M"),
        ("o4", "2022-04-04", "Shipped - Returned to Seller", "Merchant", "Set", "M", 1, 400.0, "NEW DELHI", "P3", "S1-M"),
        ("o5", "2022-04-05", "Cancelled", "Amazon", "kurta", "M", 0, 200.0, None, None, "K1-M"),
        ("o6", "2022-04-06", "Pending", "Merchant", "kurta", "M", 1, 100.0, "DELHI", None, "K1-M"),
    ]
    return views.amazon_view(_raw(rows))


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------
def test_view_outcomes_and_labels(view):
    assert view["outcome"].astype(str).tolist() == [
        "Delivered", "Delivered", "Cancelled", "Shipped, untracked", "Returned", "Cancelled", "Pending"]
    assert set(view["category"].astype(str)) == {"Kurta", "Set"}
    # RAJSHTHAN and RJ -> Rajasthan; NEW DELHI -> Delhi; missing -> Unknown
    assert view["state"].astype(str).tolist() == [
        "Maharashtra", "Maharashtra", "Rajasthan", "Rajasthan", "Delhi", "Unknown", "Delhi"]
    assert view["has_promotion"].tolist() == [True, True, False, True, True, False, False]


def test_view_net_amount_excludes_lost_lines(view):
    # Cancelled (o2 NaN, o5 200) and Returned (o4 400) are not retained.
    assert view["net_amount"].tolist()[:2] == [500.0, 300.0]
    assert view.loc[view["order_id"] == "o4", "net_amount"].item() == 0.0
    assert view.loc[view["order_id"] == "o2", "net_amount"].item() == 0.0      # cancelled: contributes 0
    assert math.isnan(view.loc[view["order_id"] == "o2", "amount"].item())     # gross Amount stays missing


# ---------------------------------------------------------------------------
# KPIs
# ---------------------------------------------------------------------------
def test_kpis_by_hand(view):
    k = am.kpis(view)
    assert k["orders"] == 6
    assert k["gross_value"] == pytest.approx(500 + 300 + 1000 + 400 + 200 + 100)
    assert k["net_value"] == pytest.approx(500 + 300 + 1000 + 100)
    assert k["cancelled_orders"] == 2
    assert k["cancel_rate"] == pytest.approx(2 / 6)
    assert k["tracked_orders"] == 2          # o1 delivered, o4 returned; o3 has no delivery tracking
    assert k["returned_orders"] == 1
    assert k["return_rate"] == pytest.approx(1 / 2)
    assert k["retained_orders"] == 3         # o1, o3, o6
    assert k["aov"] == pytest.approx(1900 / 3)
    assert k["units"] == 1 + 1 + 2 + 1
    assert k["value_lost_pct"] == pytest.approx(1 - 1900 / 2500)
    assert k["missing_amount_lines"] == 1


def test_kpis_empty_is_safe(view):
    k = am.kpis(view.iloc[0:0])
    assert k["orders"] == 0 and k["gross_value"] == 0
    assert math.isnan(k["aov"]) and math.isnan(k["cancel_rate"])


def test_metrics_by_category_counts_orders_per_group(view):
    m = am.metrics_by(view, "category", ci=True).set_index("category")
    assert m.loc["Kurta", "orders"] == 4      # o1, o2, o5, o6
    assert m.loc["Set", "orders"] == 3        # o1, o3, o4 (o1 counted in both)
    assert m.loc["Kurta", "cancelled_orders"] == 2
    assert m["net_value"].sum() == pytest.approx(am.kpis(view)["net_value"])
    assert (m["cancel_ci_low"] <= m["cancel_rate"]).all() and (m["cancel_rate"] <= m["cancel_ci_high"]).all()


def test_return_rate_is_undefined_without_tracking(view):
    untracked = view[view["order_id"] == "o3"]
    assert math.isnan(am.kpis(untracked)["return_rate"])      # unknown, not 0%


def _p(start, end):
    return am.Period(pd.Timestamp(start), pd.Timestamp(end))


def test_previous_period_rules():
    first, end = pd.Timestamp("2022-04-01"), pd.Timestamp("2022-06-29")
    # Calendar month -> month before, whatever its length.
    assert am.previous_period(_p("2022-05-01", "2022-05-31"), first, end) == _p("2022-04-01", "2022-04-30")
    # Month-to-date up to the end of the data counts as that month.
    assert am.previous_period(_p("2022-06-01", "2022-06-29"), first, end) == _p("2022-05-01", "2022-05-31")
    # Any other range -> equal-length range immediately before.
    assert am.previous_period(_p("2022-05-11", "2022-05-20"), first, end) == _p("2022-05-01", "2022-05-10")
    # Not covered by complete data -> no comparison.
    assert am.previous_period(_p("2022-04-01", "2022-04-30"), first, end) is None
    assert am.previous_period(_p("2022-04-05", "2022-04-10"), first, end) is None


def _daily_orders(counts):
    """One order line of Amount 100 per order, ``counts`` orders per day."""
    rows, n = [], 0
    for day, count in counts.items():
        for _ in range(count):
            n += 1
            rows.append((f"x{n}", day, "Shipped", "Amazon", "Set", "M", 1, 100.0, "DELHI", None, "S1-M"))
    return views.amazon_view(_raw(rows))


def test_partial_edge_days_only_flags_the_edges():
    days = pd.date_range("2022-04-01", periods=10).strftime("%Y-%m-%d")
    counts = dict(zip(days, [1, 10, 10, 10, 2, 10, 10, 10, 10, 4], strict=True))
    partial = am.partial_edge_days(_daily_orders(counts))
    # First (1) and last (4) day are truncated; the interior dip (2) is real.
    assert partial == {pd.Timestamp(days[0]), pd.Timestamp(days[-1])}


def test_compare_uses_daily_averages_over_full_days():
    april = {d: 10 for d in pd.date_range("2022-04-01", "2022-04-30").strftime("%Y-%m-%d")}
    may = {d: 10 for d in pd.date_range("2022-05-01", "2022-05-30").strftime("%Y-%m-%d")}
    v = _daily_orders({**april, **may, "2022-05-31": 1})       # last export day truncated
    partial = am.partial_edge_days(v)
    cmp = am.compare(v, _p("2022-05-01", "2022-05-31"), pd.Timestamp("2022-04-01"),
                     pd.Timestamp("2022-05-31"), partial)
    assert (cmp.days, cmp.previous_days) == (30, 30)
    assert cmp.changes["orders"] == pytest.approx(0.0)         # same pace, despite fewer orders in total
    assert cmp.changes["net_value"] == pytest.approx(0.0)


def test_weekday_profile_and_monthly_average_skip_partial_days():
    days = pd.date_range("2022-04-01", "2022-04-14").strftime("%Y-%m-%d")
    v = _daily_orders({d: (1 if i == 0 else 10) for i, d in enumerate(days)})
    partial = am.partial_edge_days(v)
    wd = am.weekday_profile(v, partial).set_index("weekday_name")
    assert wd["orders"].tolist() == [10] * 7                   # 1 Apr (a Friday) does not drag Friday down
    month = am.monthly_per_day(v, _p("2022-04-01", "2022-04-14"), partial).iloc[0]
    assert (month["covered_days"], month["orders_per_day"]) == (13, 10)


def test_trend_flags_partial_periods(view):
    window = am.Period(pd.Timestamp("2022-04-01"), pd.Timestamp("2022-04-06"))
    weekly = am.trend(view, "Weekly", window)
    # 1-3 Apr (Fri-Sun) is the tail of the week starting 28 Mar; 4-6 Apr is partial too.
    assert weekly["partial"].tolist() == [True, True]
    assert weekly["covered_days"].tolist() == [3, 3]
    daily = am.trend(view, "Daily", window)
    assert not daily["partial"].any() and len(daily) == 6


def test_daily_series_fills_missing_days(view):
    window = am.Period(pd.Timestamp("2022-03-30"), pd.Timestamp("2022-04-02"))
    s = am.daily_series(am.slice_period(view, window), "orders", window)
    assert s.tolist() == [0, 0, 1, 1]


def test_concentration_curve_and_share(view):
    curve = am.concentration_curve(view, "sku")
    assert curve["cum_share"].iloc[-1] == pytest.approx(1.0)
    assert curve["value"].is_monotonic_decreasing
    n, frac = am.items_for_share(curve, 0.5)
    assert n == 1 and frac == pytest.approx(1 / len(curve))    # S1-M (1000) alone > 50% of 1900


def test_stock_coverage_flags(view):
    inventory = pd.DataFrame({"sku": ["K1-M", "S1-M", "S1-L"], "stock": [0, 300, 5],
                              "duplicate_rows": [False, False, False]})
    window = am.Period(pd.Timestamp("2022-04-01"), pd.Timestamp("2022-04-06"))
    cov = am.stock_coverage(view, inventory, window, low_cover_days=14).set_index("sku")
    assert cov.loc["K1-M", "coverage_flag"] == "Selling, zero stock"
    assert cov.loc["K1-S", "coverage_flag"] == "Not in snapshot"
    assert cov.loc["S1-M", "coverage_flag"] == "Covered"          # 300 / (2/6 per day) = 900 days
    assert cov.loc["S1-L", "coverage_flag"] == "Covered"          # 5 / (1/6) = 30 days


def test_insights_need_enough_orders(view):
    period = am.Period(view["date"].min(), view["date"].max())
    assert insights.amazon_insights(view, am.kpis(view), period) == []


def test_size_curve_is_sorted_by_volume_and_drops_tiny_categories():
    days = ["2022-04-01"]
    big, small = _daily_orders({d: 150 for d in days}), _daily_orders({d: 120 for d in days})
    tiny = _daily_orders({d: 5 for d in days})
    v = pd.concat([small.assign(category="Blouse"), big.assign(category="Set"), tiny.assign(category="Dupatta")])
    curve = am.size_curve(v, ["S", "M"])
    assert curve.index.tolist() == ["Set", "Blouse"]          # by volume, not alphabetical; Dupatta left out
    assert curve.sum(axis=1).tolist() == [1.0, 1.0]


# ---------------------------------------------------------------------------
# Charts and tables
# ---------------------------------------------------------------------------
def test_bar_chart_keeps_negative_values_in_view():
    df = pd.DataFrame({"month": ["a", "b"], "change": [164.0, -51.0]})
    low, high = charts.bar(df, "month", "change").layout.yaxis.range
    assert low < -51 and high > 164
    assert charts.bar(df.assign(change=[5.0, 10.0]), "month", "change").layout.yaxis.range[0] == 0


def test_rows_key_changes_with_the_rows_shown():
    assert components.rows_key("t", ["a", "b"]) == components.rows_key("t", ["a", "b"])
    assert components.rows_key("t", ["a", "b"]) != components.rows_key("t", ["b", "a"])


# ---------------------------------------------------------------------------
# Inference
# ---------------------------------------------------------------------------
def test_wilson_interval_reference_values():
    lo, hi = wilson_interval([10], [100])
    # Reference: Wilson 95% CI for 10/100 is approximately (0.0552, 0.1744).
    assert lo[0] == pytest.approx(0.0552, abs=1e-4)
    assert hi[0] == pytest.approx(0.1744, abs=1e-4)
    lo0, hi0 = wilson_interval([0], [0])
    assert np.isnan(lo0[0]) and np.isnan(hi0[0])


def test_two_proportion_ztest_matches_chi_square():
    out = two_proportion_ztest(30, 100, 20, 100)
    # z^2 equals the uncorrected 2x2 chi-square statistic (2.6667 here).
    assert out["z"] ** 2 == pytest.approx(2.6667, abs=1e-3)
    assert out["p_value"] == pytest.approx(0.1025, abs=1e-3)
    assert math.isnan(two_proportion_ztest(1, 0, 1, 10)["p_value"])


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------
def test_export_neutralises_formula_cells():
    df = pd.DataFrame({"name": ["=HYPERLINK(\"x\")", "+1", "@cmd", "-2", "safe"], "value": [-1, 2, 3, 4, 5]})
    out = sanitize_for_export(df)
    assert out["name"].tolist() == ["'=HYPERLINK(\"x\")", "'+1", "'@cmd", "'-2", "safe"]
    assert out["value"].tolist() == [-1, 2, 3, 4, 5]          # numbers untouched
    assert to_csv_bytes(df).startswith(b"\xef\xbb\xbf")       # BOM for Excel


def test_excel_report_has_summary_and_sheets():
    import io

    import openpyxl
    data = excel_report({"KPIs": pd.DataFrame({"a": [1]}), "Monthly": pd.DataFrame({"b": [2]})},
                        {"Period": "May 2022"})
    wb = openpyxl.load_workbook(io.BytesIO(data))
    assert wb.sheetnames == ["Summary", "KPIs", "Monthly"]
    assert wb["Summary"]["A4"].value == "Period"
