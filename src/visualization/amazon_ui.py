"""Shared scaffolding for the four Amazon pages: control bar and filtered
context, page header with active-filter chips, the KPI strip and exports."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from src.analysis import amazon as am
from src.data import app_cache
from src.utils.export import excel_report
from src.utils.formatting import fmt_delta_pct, fmt_delta_pp, fmt_inr, fmt_int, fmt_rate
from src.visualization import components as ui
from src.visualization import filters
from src.visualization.departments import Department


@dataclass
class AmazonContext:
    flt: filters.AmazonFilters
    base: pd.DataFrame          # full view (shared, immutable)
    dims: pd.DataFrame          # non-date filters applied, all dates
    cur: pd.DataFrame           # fully filtered
    period: am.Period
    coverage: am.Period
    partial_days: frozenset     # truncated export days at the edges of the data
    k: dict                     # KPIs of the selection
    cmp: am.Comparison | None   # comparison with the previous period
    daily: pd.DataFrame         # metrics_by(cur, "date"), computed once per run
    head: DeltaGenerator        # slot above the control bar for the page header


def amazon_context() -> AmazonContext:
    ui.require_data()
    head = st.container()       # filled by header(), which needs the filtered data
    flt, actions = filters.amazon_controls()
    base = app_cache.amazon()
    lo, hi = app_cache.amazon_coverage()
    dims = flt.apply_dims(base)
    cur = am.slice_period(dims, flt.period)
    partial = app_cache.amazon_partial_days()
    first_full_day = lo
    while first_full_day in partial:
        first_full_day += pd.Timedelta(days=1)
    ctx = AmazonContext(flt, base, dims, cur, flt.period, am.Period(lo, hi), partial, am.kpis(cur),
                        am.compare(dims, flt.period, first_full_day, hi, partial),
                        am.metrics_by(cur, "date"), head)
    with actions:
        export_panel(ctx)
    return ctx


def header(ctx: AmazonContext, dept: Department, subtitle: str,
           jump: Sequence[tuple[str, str]] = ()) -> None:
    with ctx.head:
        ui.page_header(dept, subtitle, jump)
    ui.filter_chips(ctx.flt.chips(ctx.coverage), len(ctx.cur), len(ctx.base))


def partial_note(trend: pd.DataFrame, freq: str) -> None:
    """Explain incomplete buckets under a trend chart, when there are any."""
    if trend.empty or not trend["partial"].any():
        return
    if freq == "Daily":
        days = ", ".join(f"{d:%d %b}" for d in trend.loc[trend["partial"], "period"])
        st.caption(f"Partial export day(s): {days}. The drop there is missing data, not lower demand.")
    else:
        st.caption("Hatched bars are partial periods: the selection or the data does not cover every day.")


# ---------------------------------------------------------------------------
# KPI strip
# ---------------------------------------------------------------------------
_SPEC = {
    "net_value": dict(fmt=fmt_inr, delta="pct", inverse=False,
                      help="Recorded Amount on lines not cancelled, returned or lost. An upper bound: "
                           "returns of Amazon-fulfilled orders are not in the report."),
    "gross_value": dict(fmt=fmt_inr, delta="pct", inverse=False,
                        help="Sum of Amount on all order lines, including cancelled and returned. "
                             "Missing Amount values are excluded, never imputed."),
    "orders": dict(fmt=fmt_int, delta="pct", inverse=False, help="Distinct Order IDs."),
    "units": dict(fmt=fmt_int, delta="pct", inverse=False,
                  help="Quantity on lines not cancelled, returned or lost."),
    "aov": dict(fmt=lambda v: fmt_inr(v, compact=False), delta="pct", inverse=False,
                help="Net order value ÷ orders not cancelled, returned or lost."),
    "cancel_rate": dict(fmt=fmt_rate, delta="pp", inverse=True, help="Cancelled orders ÷ all orders."),
    "return_rate": dict(fmt=fmt_rate, delta="pp", inverse=True,
                        help="Returned orders ÷ shipped orders with delivery tracking. Only "
                             "Merchant-fulfilled orders are tracked; the report never records a return for "
                             "Amazon-fulfilled ones, so they are left out. Recent orders may still be returned."),
}


def has_rows(ctx: AmazonContext, key: str = "page") -> bool:
    """False, with an empty state that can clear the filters, when nothing matches."""
    return ui.has_rows(ctx.cur, on_reset=filters.reset_amazon, key=key)


def kpi_strip(ctx: AmazonContext, metrics: list[str], extra: Sequence[dict[str, Any]] = (),
              sparklines: bool = True) -> None:
    """The metrics as one shelf, the first as the lead KPI. ``extra`` adds
    page-specific ``kpi_cards`` items at the end."""
    items = []
    for m in metrics:
        spec = _SPEC[m]
        cur = ctx.k[m]
        delta, cmp_note = None, "No comparison: the data does not fully cover the period before this one."
        if ctx.cmp:
            fmt_delta = fmt_delta_pct if spec["delta"] == "pct" else fmt_delta_pp
            delta = fmt_delta(ctx.cmp.changes[m])
            cmp_note = (f"{ctx.cmp.period.label()}: {spec['fmt'](ctx.cmp.previous[m])}"
                        + (" in total; the change compares daily averages."
                           if m in am.ADDITIVE_METRICS else "."))
        spark = am.daily_series(ctx.cur, m, ctx.period, ctx.daily) if sparklines and ctx.period.days > 1 else None
        if spark is not None:
            spark = spark.ffill().fillna(0)
            if m in am.RATE_METRICS:
                spark = spark * 100
        items.append({
            "label": am.METRIC_LABELS[m], "value": spec["fmt"](cur), "delta": delta,
            "delta_color": "inverse" if spec["inverse"] else "normal",
            "help": f"{spec['help']} {cmp_note}", "chart_data": spark,
        })
    items += extra
    ui.kpi_cards(items, len(items), lead=True)
    if ctx.cmp:
        st.caption(f"Change vs {ctx.cmp.period.label()}. Values, orders and units are compared per full day "
                   f"({ctx.cmp.days} vs {ctx.cmp.previous_days} days); rates in percentage points.")


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------
_EXPORT_COLS = ["order_id", "date", "status", "outcome", "fulfilment", "sales_channel", "service_level",
                "style", "sku", "category", "size", "qty", "amount", "net_amount", "city", "state",
                "customer_type", "promotion"]


def _report_bytes(ctx: AmazonContext) -> bytes:
    cur = ctx.cur
    kpi_rows = []
    for m, label in am.METRIC_LABELS.items():
        basis = ("change in daily average, full days" if m in am.ADDITIVE_METRICS else
                 "difference (fraction)" if m in am.RATE_METRICS else "relative change")
        kpi_rows.append({"KPI": label, "Selected period": ctx.k[m],
                         "Previous period": ctx.cmp.previous[m] if ctx.cmp else None,
                         "Change": ctx.cmp.changes[m] if ctx.cmp else None,
                         "Change basis": basis if ctx.cmp else "no comparison period"})
    summary = {"Period": ctx.period.label(),
               "Comparison period": ctx.cmp.period.label() if ctx.cmp else "n/a",
               "Order lines": f"{len(cur):,}"}
    # "Period" is already listed above; the rest are the active filters.
    summary.update({lab: val for lab, val in ctx.flt.chips(ctx.coverage) if lab != "Period"})
    sheets = {
        "KPIs": pd.DataFrame(kpi_rows),
        "Monthly": am.monthly_per_day(cur, ctx.period, ctx.partial_days).drop(columns=["net_share"]),
        "Daily": ctx.daily.drop(columns=["net_share"]),
        "Outcomes": am.outcome_mix(cur),
        "Categories": am.metrics_by(cur, "category", ci=True).sort_values("net_value", ascending=False),
        "States": am.metrics_by(cur, "state").sort_values("net_value", ascending=False),
        "Top styles": am.style_leaderboard(cur).head(250),
    }
    return excel_report(sheets, summary, title="Amazon.in sales report")


def export_panel(ctx: AmazonContext) -> None:
    with st.popover("Export", icon=":material/download:", key="pop_export"):
        st.markdown("**Export** · current selection")
        if ctx.cur.empty:
            st.caption("Nothing to export for this selection.")
            return
        stamp = f"{ctx.period.start:%Y%m%d}-{ctx.period.end:%Y%m%d}"
        st.download_button("Excel report", lambda: _report_bytes(ctx),
                           file_name=f"amazon_report_{stamp}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           icon=":material/table_view:", on_click="ignore", width="stretch",
                           key="amz_xlsx", help="KPIs vs previous period, monthly & daily trends, "
                                                "outcomes, categories, states and top styles.")
        ui.download_csv(ctx.cur[_EXPORT_COLS], f"amazon_order_lines_{stamp}.csv",
                        label=f"Order lines (CSV, {len(ctx.cur):,})", key="amz_csv", width="stretch")
