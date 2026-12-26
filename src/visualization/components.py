"""Reusable Streamlit building blocks of the Aisle Analytics design system:
aisle sign (page header), shelf labels (KPIs), cards, briefing panel, method
cards for hypothesis tests, checklists, tables, charts, downloads, and
empty/missing-data states. Styles live in ``assets/aisle.css``."""
from __future__ import annotations

import html
import re
import zlib
from contextlib import contextmanager, suppress
from typing import Any, Callable, Iterable, Sequence

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from streamlit.errors import StreamlitAPIException

from src.data import app_cache
from src.utils.export import to_csv_bytes
from src.visualization import theme
from src.visualization.departments import Department


# ---------------------------------------------------------------------------
# Global styling
# ---------------------------------------------------------------------------
def inject_css() -> None:
    st.html(theme.stylesheet())      # style-only HTML takes no space on the page


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "x"


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------
def page_header(dept: Department, subtitle: str, jump: Sequence[tuple[str, str]] = ()) -> None:
    """Aisle sign plus the plain-language subject of the page. ``jump`` lists
    (label, anchor) pairs for long pages. All text is developer-authored and
    HTML-escaped."""
    links = "".join(f"<a href='#{html.escape(a)}'>{html.escape(label)}</a>" for label, a in jump)
    st.markdown(
        f"<div class='aisle-head'><div class='sign {html.escape(dept.zone)}'>"
        f"<div class='sign-no'><span class='word'>Aisle</span>{dept.aisle}</div>"
        f"<h1 class='ph-title'>{html.escape(dept.name)}</h1></div>"
        f"<div class='ph-copy'><p class='ph-eyebrow'>{html.escape(dept.subject)}</p>"
        f"<p class='ph-sub'>{html.escape(subtitle)}</p>"
        + (f"<div class='jump'>{links}</div>" if links else "") + "</div></div>",
        unsafe_allow_html=True)


def filter_chips(chips: Sequence[tuple[str, str]], n_shown: int | None = None,
                 n_total: int | None = None, unit: str = "order lines") -> None:
    """Active filters as chips plus a row count. Values are escaped."""
    items = ["<span class='chip-label'>Filters</span>"]
    if chips:
        items += [f"<span class='chip'>{html.escape(k)}: {html.escape(v)}</span>" for k, v in chips]
    else:
        items.append("<span class='chip muted'>None — all data</span>")
    if n_shown is not None and n_total:
        share = n_shown / n_total * 100
        items.append(f"<span class='chip muted'>{n_shown:,} of {n_total:,} {html.escape(unit)} "
                     f"({share:.1f}%)</span>")
    st.markdown(f"<div class='chips'>{''.join(items)}</div>", unsafe_allow_html=True)


def page_link(path: str, label: str, icon: str = ":material/arrow_forward:") -> None:
    """``st.page_link`` that degrades gracefully when a page runs outside the
    app's navigation (headless tests render pages one by one)."""
    with suppress(StreamlitAPIException, KeyError):
        st.page_link(path, label=label, icon=icon, icon_position="right")


def section(title: str, caption: str | None = None, anchor: str | None = None) -> None:
    st.space("small")
    st.subheader(title, anchor=anchor or _slug(title))
    if caption:
        st.markdown(f"<p class='section-note'>{html.escape(caption)}</p>", unsafe_allow_html=True)


@contextmanager
def card(name: str, border: bool = True):
    """A white card surface (styled through its ``st-key-card-…`` class)."""
    with st.container(border=border, key=f"card-{_slug(name)}") as c:
        yield c


def card_title(title: str, note: str | None = None) -> None:
    """Heading of a card, matching the titles drawn inside charts."""
    extra = f"<span class='card-note'>{html.escape(note)}</span>" if note else ""
    st.markdown(f"<div class='card-head'><h4 class='card-title'>{html.escape(title)}</h4>{extra}</div>",
                unsafe_allow_html=True)


def department_title(dept: Department, title: str) -> None:
    """Card heading that names another department by its aisle number."""
    st.markdown(f"<div class='dept-head'><span class='dept-no'>{dept.aisle}</span>"
                f"<h4 class='card-title'>{html.escape(title)}</h4></div>", unsafe_allow_html=True)


def _metric(item: dict[str, Any]) -> None:
    data = item.get("chart_data")
    st.metric(
        item["label"], item["value"], delta=item.get("delta"),
        delta_color=item.get("delta_color", "normal"), help=item.get("help"), border=True,
        chart_data=list(data) if data is not None and len(data) > 1 else None,
        chart_type=item.get("chart_type", "area"),
    )


def kpi_cards(items: Sequence[dict[str, Any]], columns: int | None = None, *, lead: bool = False) -> None:
    """Shelf labels. items: label, value, optional delta, delta_color, help,
    chart_data, chart_type. ``lead`` gives the first KPI the yellow label and
    more room."""
    per_row = columns or min(len(items), 4)
    slug = _slug(items[0]["label"])
    with st.container(key=f"shelf-{slug}"):
        for start in range(0, len(items), per_row):
            row = items[start:start + per_row]
            wide = lead and start == 0
            cols = st.columns([1.35] + [1] * (per_row - 1) if wide else per_row)
            for i, (col, item) in enumerate(zip(cols, row)):
                with col:
                    if wide and i == 0:
                        with st.container(key=f"lead-{slug}"):
                            _metric(item)
                    else:
                        _metric(item)


def chart(fig: go.Figure, key: str | None = None, *, selectable: bool = False,
          filename: str = "chart"):
    """Render a Plotly figure. With ``selectable`` the chart returns a
    selection event (click a mark to drill down)."""
    config = {
        "displaylogo": False,
        "toImageButtonOptions": {"format": "png", "filename": _slug(filename), "scale": 2},
        "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
    }
    if selectable:
        return st.plotly_chart(fig, width="stretch", key=key, config=config, theme=None,
                               on_select="rerun", selection_mode="points")
    st.plotly_chart(fig, width="stretch", key=key, config=config, theme=None)
    return None


def drill_chart(fig: go.Figure, key: str, state_key: str, *, axis: str = "y", filename: str = "chart") -> None:
    """Chart whose marks set ``st.session_state[state_key]`` when clicked;
    clicking the selected mark again clears it. Call it before the widget that
    owns ``state_key``.

    Each click is consumed once: the chart is remounted under a new key, so an
    old selection can neither come back nor block the next click."""
    counter = f"_{key}_clicks"
    n = st.session_state.get(counter, 0)
    clicked = selected_point(chart(fig, key=f"{key}_{n}", selectable=True, filename=filename), axis)
    if clicked is not None:
        st.session_state[state_key] = None if st.session_state.get(state_key) == clicked else clicked
        st.session_state[counter] = n + 1
        st.rerun()


def rows_key(prefix: str, ids: Iterable) -> str:
    """Widget key tied to the rows shown. Row selections are positional, so a
    table must forget its selection when filtering or searching changes it."""
    return f"{prefix}_{zlib.crc32('|'.join(map(str, ids)).encode()):08x}"


def selected_point(event, axis: str = "x") -> Any | None:
    """First selected point's category value from a plotly selection event."""
    try:
        points = event.selection.points  # type: ignore[union-attr]
    except AttributeError:
        try:
            points = event["selection"]["points"]
        except (KeyError, TypeError):
            return None
    if not points:
        return None
    return points[0].get(axis)


def table(df: pd.DataFrame, column_config: dict | None = None, height: int | str | None = None,
          hide_index: bool = True, key: str | None = None, selectable: bool = False,
          column_order: Iterable[str] | None = None):
    kwargs: dict[str, Any] = {"height": height} if height else {}
    if selectable:
        return st.dataframe(df, width="stretch", hide_index=hide_index, column_config=column_config,
                            key=key, on_select="rerun", selection_mode="single-row",
                            column_order=column_order, **kwargs)
    st.dataframe(df, width="stretch", hide_index=hide_index, column_config=column_config,
                 column_order=column_order, key=key, **kwargs)
    return None


def selected_row(event) -> int | None:
    try:
        rows = event.selection.rows  # type: ignore[union-attr]
    except AttributeError:
        return None
    return rows[0] if rows else None


def download_csv(df: pd.DataFrame, filename: str, label: str = "Download CSV",
                 key: str | None = None, help: str | None = None, width: str = "content") -> None:
    """CSV download generated only when clicked (deferred callable)."""
    st.download_button(label, lambda: to_csv_bytes(df), file_name=filename, mime="text/csv",
                       icon=":material/download:", key=key, on_click="ignore", width=width,
                       help=help or f"{len(df):,} rows · formula-like text cells are neutralised")


# ---------------------------------------------------------------------------
# Callouts and cards
# ---------------------------------------------------------------------------
def note(text: str, kind: str = "info") -> None:
    icons = {"info": ":material/info:", "warning": ":material/warning:",
             "limitation": ":material/report:", "success": ":material/check_circle:"}
    fn = {"info": st.info, "warning": st.warning, "limitation": st.warning,
          "success": st.success}[kind]
    fn(text, icon=icons[kind])


def insight_card(title: str, body: str, badges: Sequence[tuple[str, str]] = (),
                 footer: str | None = None, key: str | None = None) -> None:
    with st.container(border=True, key=f"card-{_slug(key or title)}"):
        st.markdown(f"**{title}**")
        if badges:
            st.markdown(" ".join(f":{color}-badge[{text}]" for text, color in badges))
        st.markdown(body)
        if footer:
            st.caption(footer)


def card_grid(cards: Sequence[dict[str, Any]], columns: int = 2) -> None:
    for start in range(0, len(cards), columns):
        cols = st.columns(columns)
        for col, c in zip(cols, cards[start:start + columns]):
            with col:
                insight_card(**c)


TONE_BADGE = {"positive": ("green", "Positive"), "negative": ("red", "Watch"),
              "neutral": ("blue", "Context")}


def insight_list(insights: Sequence, columns: int = 2, key_prefix: str = "ins") -> None:
    """Briefing panel: automated insights in one card, method on demand."""
    if not insights:
        st.caption("Not enough data in the current selection to derive insights "
                   "(at least 300 orders are needed).")
        return
    with card(f"{key_prefix}-briefing"):
        for start in range(0, len(insights), columns):
            cols = st.columns(columns, gap="large")
            for i, (col, ins) in enumerate(zip(cols, insights[start:start + columns])):
                with col, st.container(key=f"brief-{key_prefix}-{start + i}"):
                    color, label = TONE_BADGE.get(ins.tone, ("gray", "Context"))
                    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
                        st.badge(label, icon=ins.icon, color=color)
                        with st.popover("How this is calculated", icon=":material/calculate:", type="tertiary"):
                            st.markdown(ins.method)
                    st.markdown(f"<p class='brief-title'>{html.escape(ins.title)}</p>"
                                f"<p class='brief-body'>{html.escape(ins.body)}</p>",
                                unsafe_allow_html=True)


def fixed_results_badge() -> None:
    st.markdown("<div class='lab-tag'><strong>Analytics Lab</strong><span>Fixed results from the offline analysis "
                "(<code>scripts/build_artifacts.py</code>), not affected by the page filters.</span></div>",
                unsafe_allow_html=True)


def method_card(title: str, question: str, h0: str, h1: str, method: str,
                results: Sequence[tuple[str, str]], decision: str, interpretation: str,
                caveats: Iterable[str] = ()) -> None:
    """Hypothesis test: the question on the left, the evidence on the right."""
    with card(title):
        card_title(title)
        left, right = st.columns([1.35, 1], gap="large")
        with left:
            st.markdown(f"**Question.** {question}")
            st.markdown(f"<div class='hypotheses'><div><strong>H₀</strong>{html.escape(h0)}</div>"
                        f"<div><strong>H₁</strong>{html.escape(h1)}</div></div>", unsafe_allow_html=True)
            st.markdown(f"**Method.** {method}")
            for c in caveats:
                st.caption(f"• {c}")
        with right:
            for start in range(0, len(results), 2):
                for col, (label, value) in zip(st.columns(2), results[start:start + 2]):
                    col.metric(label, value)
            st.markdown(f"<div class='verdict'><strong>Decision (α = 0.05).</strong> {html.escape(decision)}</div>",
                        unsafe_allow_html=True)
            st.markdown(f"**Interpretation.** {interpretation}")


def checklist(rows: Iterable[tuple[str, bool, str]]) -> None:
    """(what is checked, passed, detail) rows in one panel."""
    st.markdown("<div class='checklist'>" + "".join(
        f"<div class='check {'pass' if ok else 'known'}'><span class='state'>{'Pass' if ok else 'Known issue'}</span>"
        f"<div><span class='what'>{html.escape(title)}</span>"
        f"<span class='detail'>{html.escape(detail)}</span></div></div>" for title, ok, detail in rows)
        + "</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Guards and empty states
# ---------------------------------------------------------------------------
def require_data() -> None:
    problem = app_cache.data_problem()
    if problem:
        st.error(f"**Data not available.** {problem}", icon=":material/error:")
        st.markdown("The dataset is not part of the repository. Once it is in `Data/1_Raw/`, reload this page "
                    "(README → *Installation and setup*, step 4).")
        st.stop()


def require_results(bundle: str, what: str) -> tuple[dict[str, pd.DataFrame], dict[str, Any]] | None:
    res = app_cache.results(bundle)
    if res is None:
        st.info(f"**{what} are not available.** They are produced offline by "
                "`python scripts/build_artifacts.py` (see README → *Rebuilding from the raw data*).",
                icon=":material/build:")
    return res


def empty_state(what: str = "the selected filters", on_reset: Callable[[], None] | None = None,
                key: str = "page") -> None:
    """Dashed empty shelf with the way out. ``key`` separates several on one page."""
    with st.container(key=f"empty-{key}", horizontal_alignment="center"):
        st.warning(f"No records match {what}. Widen the selection or use **Reset** in the control bar.",
                   icon=":material/filter_alt_off:")
        if on_reset:
            st.button("Clear all filters", icon=":material/restart_alt:", on_click=on_reset, type="primary",
                      key=f"empty_reset_{key}")


def has_rows(df: pd.DataFrame, what: str = "the selected filters",
             on_reset: Callable[[], None] | None = None, key: str = "page") -> bool:
    if df.empty:
        empty_state(what, on_reset, key)
        return False
    return True
