"""Plotly chart builders with one shared look (see ``theme.py``).

Every builder returns a ``go.Figure``; pages decide where to render it.
Rules applied throughout:

* one series → one colour (palette slot 1); emphasis = highlight one, mute the rest;
* categorical colours follow the entity (stable maps), never the rank;
* a single y-axis per chart (no dual axes);
* selective direct labels, recessive grid, hover on every mark;
* outcome colours only for order outcomes, always labelled.
"""
from __future__ import annotations

from typing import Iterable, Sequence

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from src.utils.formatting import fmt_compact
from src.visualization import theme as t

# Theme colours under short names, for pages that import only this module.
ACCENT = t.SERIES_1
MUTED = t.CONTEXT
PALETTE = t.PALETTE
MISSING_LABELS = {"Missing", "Unknown", "<NA>", "nan", "None"}


def style(fig: go.Figure, title: str | None = None, height: int = 360, legend: bool = True,
          x_title: str | None = None, y_title: str | None = None,
          hovermode: str | None = None) -> go.Figure:
    """Apply the template plus per-chart title, size and axis titles."""
    # A long legend wraps over the title, so it goes below the plot instead.
    names = [str(tr.name) for tr in fig.data if tr.name and tr.showlegend is not False]
    below = legend and sum(len(n) + 6 for n in names) > 60
    top = 44 if title else 12
    if legend and title and not below:
        top += 22
    fig.update_layout(
        template=t.TEMPLATE_NAME,
        title=dict(text=title) if title else None,
        height=height,
        margin=dict(t=top),
        showlegend=legend,
        legend=(dict(y=-0.16, yanchor="top", title=dict(text="")) if below else
                dict(y=1.02 if title else 1.0, title=dict(text=""))),
    )
    if hovermode:
        fig.update_layout(hovermode=hovermode)
    fig.update_xaxes(title_text=x_title)
    fig.update_yaxes(title_text=y_title)
    return fig


def _label(value: float, d3_format: str, prefix: str = "", suffix: str = "") -> str:
    """Python-side text label for a d3 format string (SI formats → 1.2M)."""
    if value is None or pd.isna(value):
        return ""
    if d3_format.endswith("s"):
        return fmt_compact(value, prefix=prefix) + suffix
    decimals = 0
    if "." in d3_format:
        tail = d3_format.split(".")[1]
        decimals = int("".join(ch_ for ch_ in tail if ch_.isdigit()) or 0)
    return f"{prefix}{value:,.{decimals}f}{suffix}"


def _headroom(fig: go.Figure, values: pd.Series, horizontal: bool, factor: float = 1.16) -> None:
    """Room for outside labels. Keeps negative values in view."""
    v = pd.to_numeric(values, errors="coerce")
    high, low = max(v.max(), 0), min(v.min(), 0)
    if pd.notna(high) and pd.notna(low) and high > low:
        pad = (high - low) * (factor - 1)
        (fig.update_xaxes if horizontal else fig.update_yaxes)(range=[low - pad if low < 0 else 0, high + pad])


# ---------------------------------------------------------------------------
# Bars
# ---------------------------------------------------------------------------
def bar(df: pd.DataFrame, x: str, y: str, title: str | None = None, *, horizontal: bool = False,
        value_format: str = ",.0f", color: str | None = None, text: bool = True,
        x_title: str | None = None, y_title: str | None = None, height: int = 360,
        highlight_missing: bool = True, color_map: dict | None = None,
        custom_hover: str | None = None, highlight: str | None = None,
        sort: bool = False, text_suffix: str = "", barmode: str = "group") -> go.Figure:
    """Bar chart. ``x`` is the category column, ``y`` the value column (also
    for horizontal bars). ``highlight`` emphasises one category."""
    data = df.copy()
    if sort:
        data = data.sort_values(y, ascending=horizontal)
    kwargs = dict(color=color, barmode=barmode, color_discrete_sequence=t.PALETTE,
                  color_discrete_map=color_map)
    if horizontal:
        fig = px.bar(data, x=y, y=x, orientation="h", **kwargs)
        if not sort:
            fig.update_yaxes(categoryorder="total ascending")
    else:
        fig = px.bar(data, x=x, y=y, **kwargs)
    if text:
        _headroom(fig, data[y], horizontal)
    if color is None and len(data) <= 4:
        fig.update_layout(bargap=0.55)   # keep few bars slim, not blocks
    if color is None:
        cats = data[x].astype(str)
        colours = []
        for c in cats:
            if highlight is not None:
                colours.append(t.SERIES_1 if c == str(highlight) else t.MUTED)
            elif highlight_missing and c in MISSING_LABELS:
                colours.append(t.MUTED)
            else:
                colours.append(t.SERIES_1)
        fig.update_traces(marker_color=colours)
    axis_val, axis_cat = ("x", "y") if horizontal else ("y", "x")
    if text:
        fig.update_traces(texttemplate=f"%{{{axis_val}:{value_format}}}{text_suffix}",
                          textposition="outside", cliponaxis=False,
                          textfont=dict(color=t.INK_2, size=11))
    fig.update_traces(hovertemplate=custom_hover or
                      f"%{{{axis_cat}}}<br>%{{{axis_val}:{value_format}}}{text_suffix}<extra></extra>")
    fig.update_xaxes(showgrid=horizontal, gridcolor=t.GRID)
    fig.update_yaxes(showgrid=not horizontal)
    return style(fig, title, height, legend=color is not None, x_title=x_title, y_title=y_title)


def rate_bars(df: pd.DataFrame, category: str, rate: str, low: str, high: str, title: str | None,
              *, reference: float | None = None, reference_label: str = "Overall",
              volume: str | None = None, volume_label: str = "orders", height: int = 420,
              highlight: str | None = None) -> go.Figure:
    """Horizontal rate bars (as %) with Wilson 95% CI whiskers and an overall
    reference line. Sorted by rate."""
    d = df.sort_values(rate, ascending=True).copy()
    pct, lo, hi = d[rate] * 100, d[low] * 100, d[high] * 100
    colours = [t.SERIES_1 if highlight is None or str(c) == str(highlight) else t.MUTED
               for c in d[category]]
    custom = np.column_stack([lo, hi, d[volume] if volume else np.zeros(len(d))])
    fig = go.Figure(go.Bar(
        x=pct, y=d[category].astype(str), orientation="h", marker_color=colours,
        error_x=dict(type="data", symmetric=False, array=hi - pct, arrayminus=pct - lo,
                     color=t.INK_2, thickness=1.2, width=3),
        customdata=custom,
        hovertemplate="%{y}<br>%{x:.2f}% (95% CI %{customdata[0]:.2f}–%{customdata[1]:.2f}%)"
                      + (f"<br>%{{customdata[2]:,.0f}} {volume_label}" if volume else "")
                      + "<extra></extra>",
    ))
    if reference is not None and pd.notna(reference):
        fig.add_vline(x=reference * 100, line_color=t.INK, line_width=1,
                      annotation_text=f"{reference_label} {reference * 100:.1f}%",
                      annotation_position="top", annotation_font=dict(size=11, color=t.INK_2))
    fig.update_xaxes(ticksuffix="%", showgrid=True, gridcolor=t.GRID, rangemode="tozero")
    fig.update_yaxes(showgrid=False)
    return style(fig, title, height, legend=False)


def outcome_bars(mix: pd.DataFrame, title: str | None = None, height: int = 300) -> go.Figure:
    """Orders by business outcome (status colours + labels, fixed order)."""
    d = mix.iloc[::-1]
    fig = go.Figure(go.Bar(
        x=d["orders"], y=d["outcome"], orientation="h",
        marker_color=[t.OUTCOME_COLORS.get(o, t.CONTEXT) for o in d["outcome"]],
        text=[f"{s * 100:.1f}%" for s in d["order_share"]], textposition="outside",
        textfont=dict(color=t.INK_2, size=11), cliponaxis=False,
        customdata=np.column_stack([d["order_share"] * 100, d["gross_value"]]),
        hovertemplate="%{y}<br>%{x:,} orders (%{customdata[0]:.1f}%)<br>"
                      "Gross value ₹%{customdata[1]:,.0f}<extra></extra>",
    ))
    _headroom(fig, d["orders"], horizontal=True, factor=1.18)
    fig.update_xaxes(showgrid=True, gridcolor=t.GRID)
    return style(fig, title, height, legend=False, x_title="Orders")


# ---------------------------------------------------------------------------
# Trends
# ---------------------------------------------------------------------------
def trend(df: pd.DataFrame, value: str, label: str, freq: str, *, value_format: str = ",.0f",
          prefix: str = "", is_rate: bool = False, previous: pd.DataFrame | None = None,
          height: int = 360, rolling: bool = True) -> go.Figure:
    """Time trend. Daily → line (+7-day rolling mean); weekly/monthly → bars
    with partial periods hatched and labelled in the hover."""
    d = df.copy()
    scale = 100 if is_rate else 1
    suffix = "%" if is_rate else ""
    fmt = ".1f" if is_rate else value_format
    fig = go.Figure()
    if freq == "Daily":
        fig.add_scatter(x=d["period"], y=d[value] * scale, mode="lines", name=label,
                        line=dict(color=t.SERIES_1, width=1.5),
                        opacity=0.55 if rolling and len(d) >= 14 else 1,
                        hovertemplate=f"%{{x|%a %d %b %Y}}<br>{prefix}%{{y:{fmt}}}{suffix}<extra>{label}</extra>")
        if rolling and len(d) >= 14 and not is_rate:
            roll = d.set_index("period")[value].rolling(7, min_periods=7).mean()
            fig.add_scatter(x=roll.index, y=roll.values, mode="lines", name="7-day average",
                            line=dict(color=t.SERIES_1, width=2.5),
                            hovertemplate=f"%{{x|%d %b}}<br>7-day avg {prefix}%{{y:{fmt}}}<extra></extra>")
        if previous is not None and len(previous):
            fig.add_scatter(x=d["period"].iloc[:len(previous)], y=previous[value].values[:len(d)] * scale,
                            mode="lines", name="Previous period", line=dict(color=t.CONTEXT, width=1.5),
                            customdata=previous["period"].dt.strftime("%d %b").values[:len(d)],
                            hovertemplate=f"Previous: %{{customdata}}<br>{prefix}%{{y:{fmt}}}{suffix}<extra></extra>")
        hover = "x unified"
    else:
        partial = d.get("partial", pd.Series(False, index=d.index)).astype(bool)
        labels = [f"{p:%d %b}" if freq == "Weekly" else f"{p:%b %Y}" for p in d["period"]]
        note = np.where(partial, [f" · partial ({c} full days)" for c in d.get("covered_days", 0)], "")
        fig.add_bar(x=labels, y=d[value] * scale, name=label,
                    marker=dict(color=t.SERIES_1,
                                pattern=dict(shape=["/" if p else "" for p in partial],
                                             fillmode="overlay", fgcolor="#FFFFFF", size=6,
                                             solidity=0.35)),
                    customdata=note,
                    hovertemplate=f"%{{x}}%{{customdata}}<br>{prefix}%{{y:{fmt}}}{suffix}<extra></extra>",
                    text=[_label(v * scale, fmt, prefix, suffix) for v in d[value]] if len(d) <= 14 else None,
                    textposition="outside", textfont=dict(color=t.INK_2, size=11), cliponaxis=False)
        if len(d) <= 14:
            _headroom(fig, d[value] * scale, horizontal=False)
        hover = "closest"
    if is_rate:
        fig.update_yaxes(ticksuffix="%", rangemode="tozero")
    else:
        fig.update_yaxes(tickprefix=prefix, rangemode="tozero")
    show_legend = freq == "Daily" and len(fig.data) > 1
    return style(fig, None, height, legend=show_legend, hovermode=hover)


def line(df: pd.DataFrame, x: str, y: str | list[str], title: str | None, y_title: str | None,
         hover_format: str = ",.0f", color: str | None = None, markers: bool = True,
         x_title: str | None = None, height: int = 340, color_map: dict | None = None) -> go.Figure:
    fig = px.line(df, x=x, y=y, color=color, markers=markers, color_discrete_sequence=t.PALETTE,
                  color_discrete_map=color_map)
    fig.update_traces(hovertemplate=f"%{{x}}<br>%{{y:{hover_format}}}<extra>%{{fullData.name}}</extra>",
                      line=dict(width=2), marker=dict(size=8))
    if isinstance(y, str) and color is None:
        fig.update_traces(line_color=t.SERIES_1, marker_color=t.SERIES_1)
    return style(fig, title, height, legend=not isinstance(y, str) or color is not None,
                 x_title=x_title, y_title=y_title)


def cumulative_share(curve: pd.DataFrame, x: str, y: str = "cum_share", title: str | None = None,
                     item_label: str = "items", threshold: float = 0.8, height: int = 340) -> go.Figure:
    """Single-axis Pareto: % of items (x) vs cumulative % of value (y)."""
    fig = go.Figure()
    fig.add_scatter(x=curve[x] * 100, y=curve[y] * 100, mode="lines", name="Cumulative share",
                    line=dict(color=t.SERIES_1, width=2.5), fill="tozeroy",
                    fillcolor=t.SERIES_1_FILL,
                    hovertemplate=f"Top %{{x:.1f}}% of {item_label}<br>%{{y:.1f}}% of value<extra></extra>")
    hit = curve[curve[y] >= threshold]
    if len(hit):
        px_, py_ = hit.iloc[0][x] * 100, threshold * 100
        fig.add_scatter(x=[px_], y=[py_], mode="markers", marker=dict(size=10, color=t.SERIES_2,
                        line=dict(color="#FFFFFF", width=2)), showlegend=False, hoverinfo="skip")
        fig.add_annotation(x=px_, y=py_, text=f"{px_:.1f}% of {item_label} → {py_:.0f}% of value",
                           showarrow=False, xanchor="left", xshift=10, yshift=-14,
                           font=dict(size=11, color=t.INK))
    fig.update_xaxes(ticksuffix="%", range=[0, 100], showgrid=True, gridcolor=t.GRID,
                     title_text=f"Share of {item_label} (ranked by value)")
    fig.update_yaxes(ticksuffix="%", range=[0, 102], title_text="Cumulative share of value")
    return style(fig, title, height, legend=False)


# ---------------------------------------------------------------------------
# Distributions, matrices, scatter
# ---------------------------------------------------------------------------
def histogram(values: pd.Series, title: str | None, x_title: str, nbins: int = 40,
              log_y: bool = False, height: int = 320) -> go.Figure:
    fig = px.histogram(values.dropna(), nbins=nbins, log_y=log_y)
    fig.update_traces(marker_color=t.SERIES_1, marker_line=dict(color="#FFFFFF", width=1),
                      hovertemplate="%{x}<br>Count: %{y:,}<extra></extra>")
    return style(fig, title, height, legend=False, x_title=x_title,
                 y_title="Count (log)" if log_y else "Count")


def box(df: pd.DataFrame, x: str, y: str, title: str | None, y_title: str,
        order: Sequence[str] | None = None, x_title: str | None = None,
        points: bool | str = False, height: int = 380, log_y: bool = False) -> go.Figure:
    fig = px.box(df, x=x, y=y, points=points,
                 category_orders={x: list(order)} if order is not None else None, log_y=log_y)
    fig.update_traces(marker_color=t.SERIES_1, line_color=t.SERIES_1, line_width=1.5,
                      fillcolor=t.SERIES_1_FILL)
    return style(fig, title, height, legend=False, x_title=x_title, y_title=y_title)


def heatmap(matrix: pd.DataFrame, title: str | None, fmt: str = ".2f", colorscale=None,
            zmid: float | None = None, x_title: str | None = None, y_title: str | None = None,
            height: int = 400, colorbar_title: str | None = None, zmin=None, zmax=None,
            text_scale: float = 1.0, suffix: str = "") -> go.Figure:
    z = matrix.to_numpy(dtype=float)
    text = np.vectorize(lambda v: "" if np.isnan(v) else format(v * text_scale, fmt) + suffix)(z)
    fig = go.Figure(go.Heatmap(
        z=z, x=[str(c) for c in matrix.columns], y=[str(i) for i in matrix.index],
        colorscale=colorscale or t.SEQUENTIAL_SCALE, zmid=zmid, zmin=zmin, zmax=zmax,
        text=text, texttemplate="%{text}", textfont=dict(size=11),
        hovertemplate="%{y} × %{x}<br>%{text}<extra></extra>",
        colorbar=dict(title=colorbar_title, thickness=10, outlinewidth=0,
                      tickformat=".0%" if (suffix == "%" and text_scale == 100) else None),
        xgap=2, ygap=2,
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False, side="bottom")
    return style(fig, title, height, legend=False, x_title=x_title, y_title=y_title)


def scatter(df: pd.DataFrame, x: str, y: str, title: str | None, *, color: str | None = None,
            hover: Iterable[str] | None = None, log_x: bool = False, log_y: bool = False,
            x_title: str | None = None, y_title: str | None = None, height: int = 400,
            size: str | None = None, color_map: dict | None = None,
            category_orders: dict | None = None, opacity: float = 0.75,
            symbols: bool = False) -> go.Figure:
    """``symbols`` adds a marker shape per colour group, so groups can be told
    apart without relying on colour."""
    fig = px.scatter(df, x=x, y=y, color=color, symbol=color if symbols else None, hover_data=list(hover or []), log_x=log_x,
                     log_y=log_y, size=size, color_discrete_sequence=t.PALETTE,
                     color_discrete_map=color_map, category_orders=category_orders, opacity=opacity)
    fig.update_traces(marker=dict(size=8 if size is None else None, line=dict(color="#FFFFFF", width=1)))
    if color is None:
        fig.update_traces(marker_color=t.SERIES_1)
    fig.update_xaxes(showgrid=True, gridcolor=t.GRID)
    return style(fig, title, height, legend=color is not None, x_title=x_title, y_title=y_title)


def confusion_matrix(cm: list[list[int]], title: str | None,
                     labels: Sequence[str] = ("Not cancelled", "Cancelled"),
                     height: int = 340) -> go.Figure:
    z = np.array(cm, dtype=float)
    row_pct = z / z.sum(axis=1, keepdims=True) * 100
    text = [[f"{int(z[i, j]):,}<br>({row_pct[i, j]:.1f}% of actual)" for j in range(2)] for i in range(2)]
    fig = go.Figure(go.Heatmap(
        z=row_pct, x=[f"Predicted: {lab}" for lab in labels], y=[f"Actual: {lab}" for lab in labels],
        colorscale=t.SEQUENTIAL_SCALE, zmin=0, zmax=100, text=text, texttemplate="%{text}",
        hovertemplate="%{y}<br>%{x}<br>%{text}<extra></extra>", showscale=False, xgap=2, ygap=2,
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return style(fig, title, height, legend=False)


def probability_distribution(df: pd.DataFrame, prob_col: str, target_col: str,
                             threshold: float, title: str | None, height: int = 320) -> go.Figure:
    d = df[[prob_col, target_col]].copy()
    d["Actual"] = np.where(d[target_col] == 1, "Cancelled", "Not cancelled")
    fig = px.histogram(d, x=prob_col, color="Actual", nbins=50, barmode="overlay",
                       histnorm="percent", opacity=0.65,
                       color_discrete_map={"Cancelled": t.SERIES_2, "Not cancelled": t.SERIES_1})
    fig.add_vline(x=threshold, line_color=t.INK, line_width=1,
                  annotation_text=f"threshold {threshold:.2f}", annotation_position="top")
    fig.update_traces(hovertemplate="p = %{x:.2f}<br>%{y:.1f}% of class<extra></extra>")
    return style(fig, title, height, x_title="Predicted probability of cancellation",
                 y_title="% of orders in class")


def waterfall(labels: Sequence[str], values: Sequence[float], measures: Sequence[str],
              title: str | None, height: int = 340) -> go.Figure:
    running, text = 0.0, []
    for v, m in zip(values, measures):
        if m == "total":
            text.append(f"{running:,.0f}")
        else:
            running += v
            text.append(f"{v:,.0f}")
    fig = go.Figure(go.Waterfall(
        x=list(labels), y=list(values), measure=list(measures), text=text, textposition="outside",
        increasing=dict(marker_color=t.SERIES_1), decreasing=dict(marker_color=t.SERIES_2),
        totals=dict(marker_color=t.INK_2), connector=dict(line=dict(color=t.AXIS, width=1)),
        hovertemplate="%{x}<br>%{y:,.0f}<extra></extra>",
    ))
    return style(fig, title, height, legend=False)
