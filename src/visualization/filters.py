"""Shared, persistent filters, shown in a control bar at the top of each page.

* Every button in the bar names a filter and its current value; the widget
  opens below it. The bar is a keyed container (``control-bar``), so the
  stylesheet can keep it in reach while the page scrolls.
* **Amazon filters** (period, category, outcome, fulfilment, state, plus
  size / service level / channel / customer type / promotion) are shared by
  the Executive Overview, Sales, Product and Orders pages. Their values live
  in ``st.session_state`` and survive page changes: ``keep_alive()`` is called
  from ``app.py`` on every run, which stops Streamlit from discarding the
  state of widgets that are not rendered on the current page.
* **International filters** (months, customers, size group) work the same
  way for the wholesale page.
* An empty multiselect means "all values". Every filter group has a reset.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Sequence

import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from src.analysis.amazon import Period
from src.config import OUTCOME_ORDER
from src.data import app_cache
from src.utils.formatting import fmt_month

AMZ = "f_amz_"
INTL = "f_intl_"
CUSTOM = "Custom range"

# key suffix -> (label, view column)
AMZ_MULTI = {
    "category": ("Category", "category"),
    "outcome": ("Order outcome", "outcome"),
    "fulfilment": ("Fulfilment", "fulfilment"),
    "state": ("Ship state", "state"),
    "size": ("Size", "size"),
    "service": ("Service level", "service_level"),
    "channel": ("Sales channel", "sales_channel"),
    "customer": ("Customer type", "customer_type"),
    "promotion": ("Promotion", "promotion"),
}
PRIMARY = ["category", "outcome", "fulfilment", "state"]
SECONDARY = ["size", "service", "channel", "customer", "promotion"]
ICONS = {"category": ":material/checkroom:", "outcome": ":material/assignment_turned_in:",
         "fulfilment": ":material/local_shipping:", "state": ":material/location_on:"}


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------
def keep_alive() -> None:
    """Re-assign filter keys so their values persist across pages."""
    for k in list(st.session_state.keys()):
        if isinstance(k, str) and (k.startswith(AMZ) or k.startswith(INTL)):
            st.session_state[k] = st.session_state[k]


# ---------------------------------------------------------------------------
# Control bar
# ---------------------------------------------------------------------------
def _summary(values: Sequence, limit: int = 1) -> str:
    """'All', 'Set' or 'Set +2': the current value shown on a filter button."""
    if not values:
        return "All"
    shown = ", ".join(map(str, values[:limit]))
    return shown + (f" +{len(values) - limit}" if len(values) > limit else "")


@contextmanager
def _control(key: str, name: str, value: str, active: bool, icon: str):
    """One filter button. An active value is highlighted through the label, not
    the key: a new key would remount the popover and close it mid-selection."""
    shown = f":yellow-background[**{value}**]" if active else f"**{value}**" if value else ""
    with st.popover(f"{name} {shown}".strip(), icon=icon, key=f"pop_{key}"):
        yield


def _actions(key: str, on_click: Callable[[], None], help: str) -> DeltaGenerator:
    """Right-hand end of the bar: Reset, and room for the page's export button."""
    end = st.container(key="control-actions", horizontal=True, vertical_alignment="center", gap="small", width="content")
    end.button("Reset", icon=":material/restart_alt:", on_click=on_click, type="tertiary", key=key, help=help)
    return end


# ---------------------------------------------------------------------------
# Amazon
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AmazonFilters:
    period: Period
    preset: str
    selections: dict = field(default_factory=dict)   # key suffix -> tuple of values

    def apply_dims(self, df: pd.DataFrame) -> pd.DataFrame:
        """All filters except the date range (used for period comparison)."""
        mask = pd.Series(True, index=df.index)
        for key, values in self.selections.items():
            if values:
                mask &= df[AMZ_MULTI[key][1]].astype(str).isin(values)
        return df[mask]

    def chips(self, coverage: Period) -> list[tuple[str, str]]:
        out = []
        if (self.period.start, self.period.end) != (coverage.start, coverage.end):
            label = self.preset if self.preset != CUSTOM else "Custom"
            out.append(("Period", f"{label} ({self.period.label()})"))
        for key, values in self.selections.items():
            if values:
                shown = ", ".join(values[:3]) + (f" +{len(values) - 3}" if len(values) > 3 else "")
                out.append((AMZ_MULTI[key][0], shown))
        return out


def _options(view: pd.DataFrame, col: str) -> list[str]:
    if col == "outcome":
        present = set(view[col].astype(str))
        return [o for o in OUTCOME_ORDER if o in present]
    return view[col].astype(str).value_counts().index.tolist()   # most frequent first


def presets(lo: pd.Timestamp, hi: pd.Timestamp) -> dict[str, tuple[date, date]]:
    """Named periods within the data coverage. Months with fewer than 7
    days of data are not offered as presets (still reachable as custom)."""
    out = {"All data": (lo.date(), hi.date())}
    for m in pd.period_range(lo, hi, freq="M"):
        start, end = max(m.start_time.normalize(), lo), min(m.end_time.normalize(), hi)
        if (end - start).days + 1 >= 7:
            partial = (end - start).days + 1 < m.days_in_month
            name = f"{m.start_time:%B %Y}" + (f" (to {end:%d %b})" if partial else "")
            out[name] = (start.date(), end.date())
    out["Last 30 days"] = ((hi - pd.Timedelta(days=29)).date(), hi.date())
    out["Last 7 days"] = ((hi - pd.Timedelta(days=6)).date(), hi.date())
    out[CUSTOM] = (lo.date(), hi.date())
    return out


def _amz_defaults(lo: pd.Timestamp, hi: pd.Timestamp) -> dict[str, object]:
    d: dict[str, object] = {f"{AMZ}preset": "All data", f"{AMZ}dates": (lo.date(), hi.date())}
    d.update({f"{AMZ}{k}": [] for k in AMZ_MULTI})
    return d


def reset_amazon() -> None:
    lo, hi = app_cache.amazon_coverage()
    for k, v in _amz_defaults(lo, hi).items():
        st.session_state[k] = v


def _on_preset() -> None:
    lo, hi = app_cache.amazon_coverage()
    name = st.session_state[f"{AMZ}preset"]
    if name != CUSTOM:
        st.session_state[f"{AMZ}dates"] = presets(lo, hi)[name]


def _on_dates() -> None:
    st.session_state[f"{AMZ}preset"] = CUSTOM


def _clean_range(picked, lo: date, hi: date) -> tuple[date, date]:
    if isinstance(picked, (list, tuple)):
        if len(picked) == 2:
            start, end = picked
        elif len(picked) == 1:
            start = end = picked[0]
        else:
            start, end = lo, hi
    elif picked:
        start = end = picked
    else:
        start, end = lo, hi
    start, end = max(min(start, hi), lo), max(min(end, hi), lo)
    return (start, end) if start <= end else (end, start)


def _period_label(lo: pd.Timestamp, hi: pd.Timestamp) -> str:
    preset = st.session_state[f"{AMZ}preset"]
    if preset != CUSTOM:
        return preset
    start, end = _clean_range(st.session_state[f"{AMZ}dates"], lo.date(), hi.date())
    return f"{start:%d %b} – {end:%d %b}"


def amazon_controls() -> tuple[AmazonFilters, DeltaGenerator]:
    """Render the bar; returns the filters and the slot for the export button."""
    view = app_cache.amazon()
    lo, hi = app_cache.amazon_coverage()
    for k, v in _amz_defaults(lo, hi).items():
        st.session_state.setdefault(k, v)
    options = presets(lo, hi)
    if st.session_state[f"{AMZ}preset"] not in options:      # stale preset name
        st.session_state[f"{AMZ}preset"] = "All data"

    bar = st.container(key="control-bar", horizontal=True, vertical_alignment="center", gap="small")
    with bar:
        full = st.session_state[f"{AMZ}preset"] == "All data"
        with _control("period", "Period", _period_label(lo, hi), not full, ":material/calendar_month:"):
            st.selectbox("Period", list(options), key=f"{AMZ}preset", on_change=_on_preset,
                         help="Quick periods. Editing the dates switches to a custom range.")
            st.date_input("Date range", value=(lo.date(), hi.date()), key=f"{AMZ}dates",
                          min_value=lo.date(), max_value=hi.date(),
                          on_change=_on_dates, format="DD/MM/YYYY",
                          help=f"Data covers {lo:%d %b %Y} – {hi:%d %b %Y}.")
        for k in PRIMARY:
            label, col = AMZ_MULTI[k]
            chosen = st.session_state.get(f"{AMZ}{k}") or []
            with _control(k, label, _summary(chosen), bool(chosen), ICONS[k]):
                st.multiselect(label, _options(view, col), key=f"{AMZ}{k}", placeholder="All")
        n_more = sum(bool(st.session_state.get(f"{AMZ}{k}")) for k in SECONDARY)
        with _control("more", "More filters", f"{n_more} active" if n_more else "", n_more > 0, ":material/tune:"):
            for k in SECONDARY:
                label, col = AMZ_MULTI[k]
                st.multiselect(label, _options(view, col), key=f"{AMZ}{k}", placeholder="All")
        actions = _actions("amz_reset", reset_amazon, "Clear every Amazon filter")

    start, end = _clean_range(st.session_state[f"{AMZ}dates"], lo.date(), hi.date())
    selections = {k: tuple(st.session_state.get(f"{AMZ}{k}") or ()) for k in AMZ_MULTI}
    return AmazonFilters(Period(pd.Timestamp(start), pd.Timestamp(end)),
                         st.session_state[f"{AMZ}preset"], selections), actions


# ---------------------------------------------------------------------------
# International (wholesale)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class IntlFilters:
    start: pd.Timestamp
    end: pd.Timestamp
    customers: tuple
    size_groups: tuple
    full_range: bool

    def apply(self, df: pd.DataFrame) -> pd.DataFrame:
        d = df[df["month"].between(self.start, self.end)]
        if self.customers:
            d = d[d["customer"].isin(self.customers)]
        if self.size_groups:
            d = d[d["size_group"].isin(self.size_groups)]
        return d

    def chips(self) -> list[tuple[str, str]]:
        out = []
        if not self.full_range:
            out.append(("Months", f"{fmt_month(self.start)} – {fmt_month(self.end)}"))
        if self.customers:
            out.append(("Customers", ", ".join(self.customers[:2])
                        + (f" +{len(self.customers) - 2}" if len(self.customers) > 2 else "")))
        if self.size_groups:
            out.append(("Size group", ", ".join(self.size_groups)))
        return out


def reset_intl() -> None:
    months = sorted(app_cache.international()["month"].unique())
    st.session_state[f"{INTL}months"] = (months[0], months[-1])
    st.session_state[f"{INTL}customers"] = []
    st.session_state[f"{INTL}size"] = []


def intl_controls() -> tuple[IntlFilters, DeltaGenerator]:
    """Render the wholesale bar; returns the filters and the slot for the export button."""
    intl = app_cache.international()
    months = sorted(intl["month"].unique())
    st.session_state.setdefault(f"{INTL}months", (months[0], months[-1]))
    st.session_state.setdefault(f"{INTL}customers", [])
    st.session_state.setdefault(f"{INTL}size", [])
    bar = st.container(key="control-bar", horizontal=True, vertical_alignment="center", gap="small")
    with bar:
        a, b = st.session_state[f"{INTL}months"]
        full = (a, b) == (months[0], months[-1])
        with _control("months", "Months", "All" if full else f"{fmt_month(a)} – {fmt_month(b)}", not full,
                      ":material/calendar_month:"):
            # `value` must be a tuple so Streamlit builds a *range* slider; the
            # persisted session-state value takes precedence over it.
            st.select_slider("Months", options=months, value=(months[0], months[-1]), key=f"{INTL}months",
                             format_func=fmt_month)
        chosen = st.session_state[f"{INTL}customers"]
        customers = intl.groupby("customer")["gross_amt"].sum().sort_values(ascending=False).index.tolist()
        with _control("customers", "Customer", _summary(chosen), bool(chosen), ":material/storefront:"):
            st.multiselect("Customer", customers, key=f"{INTL}customers", placeholder="All (type to search)",
                           help="Ordered by gross amount. Type to search.")
        chosen = st.session_state[f"{INTL}size"]
        with _control("sizes", "Size group", _summary(chosen), bool(chosen), ":material/straighten:"):
            st.multiselect("Size group", ["Standard", "Extended", "Free Size", "Other"], key=f"{INTL}size",
                           placeholder="All", help="Standard XS–XXXL · Extended 4XL–6XL · Free Size · "
                                                   "Other = labels such as 'S TO XXL'.")
        actions = _actions("intl_reset", reset_intl, "Clear every wholesale filter")
    picked = st.session_state[f"{INTL}months"]
    start, end = picked if isinstance(picked, (list, tuple)) and len(picked) == 2 else (months[0], months[-1])
    return IntlFilters(pd.Timestamp(start), pd.Timestamp(end),
                       tuple(st.session_state[f"{INTL}customers"]),
                       tuple(st.session_state[f"{INTL}size"]),
                       (start, end) == (months[0], months[-1])), actions
