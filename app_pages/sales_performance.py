"""Sales performance — trends, timing, geography (state → city drill-down)
and channel / segment comparison for the Amazon.in channel."""
import streamlit as st

from src.analysis import amazon as am
from src.utils.formatting import fmt_inr, fmt_int, fmt_rate
from src.visualization import amazon_ui as aui
from src.visualization import charts as ch
from src.visualization import components as ui
from src.visualization import departments as dept

ctx = aui.amazon_context()
aui.header(ctx, dept.SALES,
           "Revenue and order trends, when customers buy, where orders ship to, and how channels "
           "and customer segments compare.",
           jump=[("Trend explorer", "trend"), ("When customers buy", "timing"),
                 ("Ship-to locations", "locations"), ("Channels and segments", "segments")])
if not aui.has_rows(ctx):
    st.stop()

aui.kpi_strip(ctx, ["net_value", "gross_value", "orders", "units", "aov"])

MONEY = {"net_value", "gross_value", "aov"}
CFG_MONEY = lambda label: st.column_config.NumberColumn(label, format="₹%,.0f")  # noqa: E731
CFG_COUNT = lambda label: st.column_config.NumberColumn(label, format="%,d")     # noqa: E731
CFG_PCT = lambda label: st.column_config.NumberColumn(label, format="%.1f%%")    # noqa: E731

# ---------------------------------------------------------------------------
# Trend explorer
# ---------------------------------------------------------------------------
ui.section("Trend explorer", "Pick a metric and granularity. The daily view shows a 7-day average and can "
                             "overlay the comparison period.", anchor="trend")
with ui.card("sales-trend"):
    c1, c2, c3 = st.columns([1.2, 1.2, 1], vertical_alignment="bottom")
    metric = c1.selectbox("Metric", list(am.METRIC_LABELS), format_func=am.METRIC_LABELS.get,
                          key="sp_metric")
    freq = c2.segmented_control("Granularity", ["Daily", "Weekly", "Monthly"], default="Daily",
                                key="sp_freq") or "Daily"
    can_compare = ctx.cmp is not None and freq == "Daily"
    compare = c3.toggle("Overlay previous period", key="sp_compare", disabled=not can_compare,
                        help="Daily granularity only, and only when the data fully covers the "
                             "period before the selected one.")
    tr = am.trend(ctx.cur, freq, ctx.period, ctx.partial_days)
    prev_tr = (am.trend(am.slice_period(ctx.dims, ctx.cmp.period), "Daily", ctx.cmp.period)
               if compare and can_compare else None)
    ui.chart(ch.trend(tr, metric, am.METRIC_LABELS[metric], freq,
                      prefix="₹" if metric in MONEY else "", is_rate=metric in am.RATE_METRICS,
                      previous=prev_tr, height=360),
             key="sp_trend", filename=f"trend_{metric}_{freq}")
    aui.partial_note(tr, freq)
    with st.expander("Data table", icon=":material/table:"):
        show = tr.copy()
        show["period"] = show["period"].dt.date
        ui.table(show[["period", "orders", "units", "gross_value", "net_value", "aov", "cancel_rate",
                       "return_rate", "partial"]],
                 column_config={"period": "Period", "orders": CFG_COUNT("Orders"), "units": CFG_COUNT("Units"),
                                "gross_value": CFG_MONEY("Gross value"),
                                "net_value": CFG_MONEY("Net value"), "aov": CFG_MONEY("AOV"),
                                "cancel_rate": st.column_config.NumberColumn("Cancel rate", format="percent"),
                                "return_rate": st.column_config.NumberColumn("Return rate", format="percent"),
                                "partial": st.column_config.CheckboxColumn("Partial period")},
                 height=280)
        ui.download_csv(tr, f"trend_{freq.lower()}.csv", key="sp_trend_csv")

# ---------------------------------------------------------------------------
# Timing
# ---------------------------------------------------------------------------
ui.section("When customers buy", anchor="timing")
c1, c2 = st.columns([1, 1.5], gap="medium")
with c1, ui.card("sales-weekday"):
    wd = am.weekday_profile(ctx.cur, ctx.partial_days)
    best = wd.loc[wd["net_value"].idxmax()] if len(wd) else None
    ui.card_title("Net order value per day, by weekday")
    ui.chart(ch.bar(wd.assign(day=wd["weekday_name"].str[:3]), "day", "net_value", value_format=",.3s",
                    y_title="₹ per day", height=260,
                    highlight=best["weekday_name"][:3] if best is not None else None),
             key="sp_weekday", filename="weekday_profile")
    if best is not None:
        worst = wd.loc[wd["net_value"].idxmin()]
        spread = best["net_value"] / worst["net_value"] - 1 if worst["net_value"] else float("nan")
        st.caption(f"{best['weekday_name']} is the strongest day ({fmt_inr(best['net_value'])}/day), "
                   f"{fmt_rate(spread)} above {worst['weekday_name']}. Averages over full days only.")
with c2, ui.card("sales-months"):
    ui.card_title("Month-by-month comparison")
    mon = am.monthly_per_day(ctx.cur, ctx.period, ctx.partial_days)
    if len(mon):
        mon = mon.assign(month=mon["period"].dt.strftime("%b %Y"),
                         mom_per_day=mon["net_per_day"].pct_change(fill_method=None) * 100)
        ui.table(mon[["month", "covered_days", "orders", "net_value", "net_per_day", "mom_per_day",
                      "aov", "cancel_rate"]],
                 column_config={"month": "Month", "covered_days": st.column_config.NumberColumn("Full days"),
                                "orders": st.column_config.NumberColumn("Orders", format="%,d"),
                                "net_value": CFG_MONEY("Net value"),
                                "net_per_day": CFG_MONEY("Net / day"),
                                "mom_per_day": st.column_config.NumberColumn("Δ per day", format="%+.1f%%"),
                                "aov": CFG_MONEY("AOV"),
                                "cancel_rate": st.column_config.NumberColumn("Cancel rate", format="percent")})
        edge = ", ".join(f"{d:%d %b}" for d in sorted(ctx.partial_days))
        st.caption("Months are compared **per full day**, because the first and last months are incomplete"
                   + (f". Partial export days left out of the averages: {edge}." if edge else "."))

# ---------------------------------------------------------------------------
# Geography with drill-down
# ---------------------------------------------------------------------------
ui.section("Ship-to locations", "Click a state bar, or pick one from the list, to drill into its cities.",
           anchor="locations")
geo = am.metrics_by(ctx.cur, "state").sort_values("net_value", ascending=False)
geo = geo[geo["state"] != "Unknown"]
state_options = geo["state"].tolist()

st.session_state.setdefault("sp_state", None)
if st.session_state["sp_state"] not in state_options:
    st.session_state["sp_state"] = None

c1, c2 = st.columns([1.1, 1], gap="medium")
with c1, ui.card("sales-states"):
    top = geo.head(15)
    ui.card_title("Top 15 states by net order value")
    ui.drill_chart(ch.bar(top, "state", "net_value", horizontal=True, value_format=",.3s",
                          x_title="Net order value (₹)", height=470,
                          highlight=st.session_state["sp_state"]),
                   key="sp_state_chart", state_key="sp_state", filename="states")

def _clear_state() -> None:
    st.session_state["sp_state"] = None


def _all_states(height: int) -> None:
    geo_tbl = geo.assign(net_share=geo["net_share"] * 100)
    ui.table(geo_tbl[["state", "orders", "units", "net_value", "net_share", "aov", "cancel_rate", "return_rate"]],
             column_config={"state": "State", "orders": CFG_COUNT("Orders"), "units": CFG_COUNT("Units"),
                            "net_value": CFG_MONEY("Net value"), "net_share": CFG_PCT("Share"),
                            "aov": CFG_MONEY("AOV"),
                            "cancel_rate": st.column_config.NumberColumn("Cancel rate", format="percent"),
                            "return_rate": st.column_config.NumberColumn("Return rate", format="percent")},
             height=height)
    ui.download_csv(geo, "states.csv", key="sp_geo_csv")


with c2, ui.card("sales-cities"):
    st.selectbox("State drill-down", state_options, key="sp_state", placeholder="Choose a state …")
    sel = st.session_state["sp_state"]
    if sel:
        sub = ctx.cur[ctx.cur["state"] == sel]
        sk = am.kpis(sub)
        k1, k2 = st.columns(2)
        k3, k4 = st.columns(2)
        k1.metric("Net value", fmt_inr(sk["net_value"]))
        k2.metric("Orders", fmt_int(sk["orders"]))
        k3.metric("AOV", fmt_inr(sk["aov"], compact=False))
        k4.metric("Cancel rate", fmt_rate(sk["cancel_rate"]),
                  delta=f"{(sk['cancel_rate'] - ctx.k['cancel_rate']) * 100:+.1f} pp vs all",
                  delta_color="inverse")
        cities = am.metrics_by(sub, "city").sort_values("net_value", ascending=False).head(10)
        ui.chart(ch.bar(cities, "city", "net_value", f"Top cities in {sel}", horizontal=True,
                        value_format=",.3s", x_title="Net order value (₹)", height=330),
                 key="sp_city_chart", filename=f"cities_{sel}")
        st.button("Clear selection", icon=":material/close:", key="sp_clear", type="tertiary",
                  on_click=_clear_state)
    else:
        share5 = geo.head(5)["net_value"].sum() / geo["net_value"].sum() if geo["net_value"].sum() else 0
        n_states = int((~geo["state"].str.startswith("APO")).sum())
        st.info(f"Orders shipped to **{n_states}** states and union territories. The top 5 account for "
                f"**{fmt_rate(share5)}** of net order value. Select a state to see its cities and KPIs.",
                icon=":material/touch_app:")
        ui.card_title("All states")          # fills the panel until a state is chosen
        _all_states(height=240)

if st.session_state["sp_state"]:
    with st.expander("All states", icon=":material/table:"):
        _all_states(height=360)

# ---------------------------------------------------------------------------
# Segments
# ---------------------------------------------------------------------------
ui.section("Channels and customer segments", anchor="segments")
DIMS = {"fulfilment": "Fulfilment", "service_level": "Service level", "customer_type": "Customer type (B2B/B2C)",
        "sales_channel": "Sales channel", "promotion": "Promotion"}
dim = st.segmented_control("Compare by", list(DIMS), format_func=DIMS.get, default="fulfilment",
                           key="sp_dim") or "fulfilment"
seg = am.metrics_by(ctx.cur, dim).sort_values("net_value", ascending=False)
seg["order_share"] = seg["orders"] / seg["orders"].sum()
c1, c2 = st.columns([1, 1.7], gap="medium")
with c1, ui.card("sales-seg-chart"):
    ui.chart(ch.bar(seg, dim, "aov", "Average order value (₹)", horizontal=True, value_format=",.0f",
                    height=110 + 46 * len(seg)), key="sp_seg_chart", filename=f"aov_by_{dim}")
with c2, ui.card("sales-seg-table"):
    cols = [dim, "orders", "order_share", "net_value", "net_share", "aov", "return_rate"]
    if dim != "promotion":
        cols.insert(6, "cancel_rate")
    ui.table(seg[cols], column_config={
        dim: DIMS[dim], "orders": st.column_config.NumberColumn("Orders", format="%,d"),
        "order_share": st.column_config.NumberColumn("Share of orders", format="percent"),
        "net_value": CFG_MONEY("Net value"),
        "net_share": st.column_config.NumberColumn("Share of net", format="percent"),
        "aov": CFG_MONEY("AOV"),
        "cancel_rate": st.column_config.NumberColumn("Cancel rate", format="percent"),
        "return_rate": st.column_config.NumberColumn("Return rate", format="percent")})
    if dim == "promotion":
        st.caption("Read with care: nearly every shipped Merchant order carries a promotion id and almost no "
                   "cancelled line does. Cancellation rates are therefore hidden, and the AOV gap partly reflects "
                   "fulfilment. Set the Fulfilment filter to Amazon for a like-for-like comparison.")
    elif dim == "fulfilment":
        st.caption("Amazon-fulfilled orders show no return rate because the report does not track their "
                   "deliveries or returns.")
    elif dim == "sales_channel":
        st.caption("'Non-Amazon' covers very few orders; treat its rates as indicative only.")
    else:
        st.caption("Segments are compared descriptively; differences are associations, not causes.")
