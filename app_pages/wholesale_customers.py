"""Wholesale customers — international wholesale sales: performance,
customer concentration, a customer explorer, purchasing-behaviour tests,
customer segmentation (K-Means) and sales forecasting."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.analysis import descriptive as d
from src.analysis import wholesale as ws
from src.data import app_cache
from src.utils.formatting import effect_label, fmt_compact, fmt_date, fmt_int, fmt_month, fmt_num, fmt_p, fmt_pct, fmt_rate
from src.visualization import charts as ch
from src.visualization import components as ui
from src.visualization import departments as dept
from src.visualization import filters
from src.visualization import theme as th

ui.require_data()
head = st.container()          # the page header goes above the control bar
flt, actions = filters.intl_controls()
intl = app_cache.international()
intl_full = app_cache.dataset("international_full")
view = flt.apply(intl)
data_end = intl["date"].max()

with head:
    ui.page_header(dept.CUSTOMERS,
                   f"International wholesale sales, {fmt_month(intl['date'].min())} – {fmt_month(data_end)}: "
                   "who buys, how concentrated revenue is, and how purchasing behaves. "
                   "The source does not state a currency, so amounts carry no symbol.")
ui.filter_chips(flt.chips(), len(view), len(intl), "records")

tab_perf, tab_cust, tab_stat, tab_seg, tab_fc = st.tabs([
    ":material/bar_chart: Performance", ":material/person_search: Customer explorer",
    ":material/science: Analytics Lab · Statistical tests", ":material/groups: Segmentation",
    ":material/trending_up: Future Outlook · Forecasting"])

with actions, st.popover("Export", icon=":material/download:", key="pop_export"):
    st.markdown("**Export** · current selection")
    ui.download_csv(view, "wholesale_records.csv", label=f"Records (CSV, {len(view):,})", key="intl_csv",
                    width="stretch")

# ===========================================================================
# Performance
# ===========================================================================
with tab_perf:
    if ui.has_rows(view, on_reset=filters.reset_intl):
        k = ws.customer_kpis(view)
        cust = d.customer_summary(view)
        ui.kpi_cards([
            {"label": "Gross amount", "value": fmt_compact(k["gross_amount"]),
             "help": "Sum of the recorded gross amount after de-duplication."},
            {"label": "Customers", "value": fmt_int(k["customers"])},
            {"label": "Pieces", "value": fmt_int(k["pieces"])},
            {"label": "Per customer", "value": fmt_compact(k["gross_per_customer"]),
             "help": "Average gross amount per customer."},
            {"label": "Top-5 share", "value": fmt_pct(d.top_n_share(cust, 5), 1),
             "help": "Share of gross amount from the five largest customers."},
            {"label": "Repeat buyers", "value": fmt_rate(k["repeat_share"]),
             "help": f"{fmt_int(k['repeat_customers'])} customers bought in two or more months."},
        ], columns=6, lead=True)

        ui.section("Monthly performance")
        with ui.card("ws-monthly"):
            mon = d.intl_monthly(view)
            metric = st.segmented_control("Metric", ["Gross amount", "Pieces", "Customers", "Gross per piece"],
                                          default="Gross amount", key="intl_metric", label_visibility="collapsed")
            col = {"Gross amount": "gross_amount", "Pieces": "pieces", "Customers": "unique_customers",
                   "Gross per piece": "gross_per_piece"}[metric or "Gross amount"]
            covered = []
            for mth in mon["month"]:
                end = min(mth + pd.offsets.MonthEnd(0), data_end)
                covered.append((end - mth).days + 1)
            mon = mon.assign(period=mon["month"], covered_days=covered,
                             partial=[c < mth.days_in_month for c, mth in zip(covered, mon["month"], strict=True)])
            ui.chart(ch.trend(mon, col, metric or "Gross amount", "Monthly",
                              value_format=",.3s" if col == "gross_amount" else ",.0f", height=340),
                     key="ws_monthly_chart", filename=f"wholesale_{col}")
            st.caption(f"Hatched = partial month (data ends {fmt_date(data_end)}). April–May 2022 records have "
                       "no SKU, and gross per piece is higher in those months, so read them with care.")

        ui.section("Customer concentration")
        curve = ws.concentration_curve(view)
        c1, c2 = st.columns([1, 1.15], gap="medium")
        with c1, ui.card("ws-curve"):
            ui.chart(ch.cumulative_share(curve, "customer_pct", item_label="customers", height=340),
                     key="ws_curve", filename="customer_concentration")
            n80 = int((cust["cumulative_share_pct"] < 80).sum()) + 1
            st.caption(f"{fmt_int(min(n80, len(cust)))} of {fmt_int(len(cust))} customers generate 80% of gross "
                       f"amount; the top 10 hold {fmt_pct(d.top_n_share(cust, 10), 1)}.")
        with c2, ui.card("ws-top"):
            top = cust.head(15)
            ui.chart(ch.bar(top, "customer", "gross_amount", "Top 15 customers by gross amount", horizontal=True,
                            value_format=",.3s", x_title="Gross amount", height=380), key="ws_top",
                     filename="top_customers")

        c1, c2 = st.columns(2, gap="medium")
        with c1, ui.card("ws-sizes"):
            ui.chart(ch.bar(ws.pieces_by_size(view), "size", "pieces", "Pieces by size", y_title="Pieces", height=320),
                     key="ws_sizes", filename="pieces_by_size")
        with c2, ui.card("ws-missing"):
            m2 = mon.assign(Month=mon["month"].map(fmt_month))
            ui.chart(ch.bar(m2, "Month", "missing_sku_pct", "Records without SKU (% of month)", value_format=".0f",
                            y_title="%", height=320, text_suffix="%"), key="ws_missing", filename="missing_sku")

        with st.expander("De-duplication applied to this dataset", icon=":material/rule:"):
            dd = d.dedup_comparison(intl_full, app_cache.dataset("international"))
            ui.table(dd, column_config={
                "metric": "Metric", "before": st.column_config.NumberColumn("Before", format="%,.0f"),
                "after": st.column_config.NumberColumn("After", format="%,.0f"),
                "removed": st.column_config.NumberColumn("Removed", format="%,.0f"),
                "removed_pct": st.column_config.NumberColumn("Removed %", format="%.1f%%")})
            st.markdown("Rows sharing the same **date, customer, style, SKU and size** were treated as duplicates "
                        "(first kept); rows with any of these missing were kept. There is no transaction ID to "
                        "confirm this, so all international figures depend on this documented assumption.")
            imp = d.sku_missingness_impact(view)
            ui.table(imp, column_config={
                "sku_status": "SKU", "gross_amount": st.column_config.NumberColumn("Gross amount", format="%,.0f"),
                "record_pct": st.column_config.NumberColumn("Records %", format="%.1f%%"),
                "gross_pct": st.column_config.NumberColumn("Gross %", format="%.1f%%")})

# ===========================================================================
# Customer explorer
# ===========================================================================
with tab_cust:
    if ui.has_rows(view, on_reset=filters.reset_intl, key="explorer"):
        seg_res = app_cache.results("segmentation")
        seg_map = seg_res[0]["customers"].set_index("customer")["segment"] if seg_res else pd.Series(dtype=str)
        table_df = ws.customer_table(view)
        short_segment = seg_map.astype(str).str.split(",").str[0]        # "High-value", "Lower-value"
        table_df["segment"] = table_df["customer"].map(short_segment).fillna("—")
        q = st.text_input("Search customer", key="ws_q", placeholder="e.g. BOUTIQUE", icon=":material/search:")
        if q:
            table_df = table_df[table_df["customer"].str.contains(q.strip(), case=False, na=False, regex=False)]
        table_df = table_df.reset_index(drop=True)
        st.caption(f"{fmt_int(len(table_df))} customers · select a row for the customer's profile.")
        ev = ui.table(table_df[["rank", "customer", "segment", "gross_amount", "share", "pieces", "records",
                                "styles", "active_months", "first_purchase", "last_purchase"]],
                      column_config={"rank": st.column_config.NumberColumn("#", width="small"),
                                     "customer": "Customer", "segment": "Segment (K-Means)",
                                     "gross_amount": st.column_config.NumberColumn("Gross amount", format="%,.0f"),
                                     "share": st.column_config.ProgressColumn(
                                         "Share", format="percent", min_value=0.0,
                                         max_value=float(max(table_df["share"].max(), 0.01)) if len(table_df) else 1.0),
                                     "active_months": "Active months",
                                     "pieces": st.column_config.NumberColumn("Pieces", format="%,.0f"),
                                     "records": st.column_config.NumberColumn("Records", format="%,d"),
                                     "styles": st.column_config.NumberColumn("Styles", format="%,d"),
                                     "first_purchase": st.column_config.DateColumn("First"),
                                     "last_purchase": st.column_config.DateColumn("Last")},
                      height=360, key=ui.rows_key("ws_table", table_df["customer"]), selectable=True)
        ui.download_csv(table_df, "customers.csv", key="ws_cust_csv")
        r = ui.selected_row(ev)
        if r is not None and r < len(table_df):
            name = table_df.loc[r, "customer"]
            det = ws.customer_detail(view, name)
            row = table_df.loc[r]
            with ui.card("ws-detail"):
                st.markdown(f"#### :material/storefront: {name}")
                st.caption(f"Segment: {row['segment']} · first purchase {fmt_date(row['first_purchase'])} · "
                           f"last {fmt_date(row['last_purchase'])}")
                kk = st.columns(4)
                kk[0].metric("Gross amount", fmt_compact(row["gross_amount"]))
                kk[1].metric("Share of selection", fmt_rate(row["share"]))
                kk[2].metric("Pieces", fmt_int(row["pieces"]))
                kk[3].metric("Average rate", fmt_num(row["avg_rate"], 0), help="Gross amount ÷ pieces.")
                c1, c2 = st.columns([1.3, 1])
                with c1:
                    mm = det["monthly"].assign(Month=det["monthly"]["month"].map(fmt_month))
                    ui.chart(ch.bar(mm, "Month", "gross_amount", "Gross amount by month", value_format=",.3s",
                                    height=280), key="ws_det_month", filename=f"{name}_monthly")
                with c2:
                    ui.chart(ch.bar(det["sizes"], "size", "pieces", "Pieces by size", height=280),
                             key="ws_det_sizes", filename=f"{name}_sizes")
                ui.card_title("Top styles")
                ui.table(det["styles"].head(10), column_config={
                    "style": "Style", "gross_amount": st.column_config.NumberColumn("Gross amount", format="%,.0f"),
                    "pieces": st.column_config.NumberColumn("Pieces", format="%,.0f")})
        else:
            st.caption(":material/touch_app: Select a customer row to open the profile.")

# ===========================================================================
# Statistical tests (fixed results)
# ===========================================================================
with tab_stat:
    ui.fixed_results_badge()
    stat = ui.require_results("statistical", "Statistical results")
    if stat:
        t, m = stat
        sp = m["spearman"]
        ui.method_card(
            "Test 1 · Purchase frequency vs average rate",
            "Do customers who buy more often pay a different average price per piece?",
            "No monotonic relationship between purchase frequency and average rate.",
            "A monotonic relationship exists.",
            f"Spearman rank correlation at customer level ({sp['n']} customers): number of purchase records "
            "vs mean rate.",
            [("ρ", f"{sp['rho']:.4f}"), ("p-value", fmt_p(sp["p_value"])), ("Customers", str(sp["n"]))],
            "Reject H₀." if sp["reject_h0"] else "Fail to reject H₀.",
            f"The correlation is {effect_label(sp['rho'], 'rho')} (ρ = {sp['rho']:.2f}) and "
            f"{'statistically significant' if sp['reject_h0'] else 'not statistically significant'}: "
            + ("there is no evidence that frequent buyers receive lower or higher prices."
               if not sp["reject_h0"] else "frequent buyers pay systematically different prices."),
            ["Average rate also depends on product mix, which differs between customers."],
        )
        ui.chart(ch.scatter(t["spearman_customers"], "purchase_frequency", "avg_rate",
                            "Customers: purchase frequency vs average rate", log_x=True, hover=["customer"],
                            x_title="Purchase records (log scale)", y_title="Average rate", height=360),
                 key="st_spearman", filename="frequency_vs_rate")
        ks = m["kw_size"]
        other = intl[intl["size_group"] == "Other"]
        ui.method_card(
            "Test 2 · Rate across product size groups",
            "Do piece rates differ between Standard (XS–XXXL), Extended (4XL–6XL) and Free sizes?",
            "Rate distributions are equal across size groups.", "At least one size group differs.",
            f"Kruskal-Wallis H test on {fmt_int(ks['n'])} transactions with a mapped size; post-hoc Dunn tests "
            "with Holm correction; effect size ε².",
            [("H", fmt_num(ks["H"])), ("p-value", fmt_p(ks["p_value"])), ("ε²", f"{ks['epsilon_squared']:.4f}"),
             ("Pairs that differ", f"{ks['dunn_significant_pairs']} / {ks['dunn_total_pairs']}")],
            "Reject H₀." if ks["reject_h0"] else "Fail to reject H₀.",
            f"Rates differ between size groups, but the effect is "
            f"**{effect_label(ks['epsilon_squared'], 'epsilon_squared')}** (ε² = {ks['epsilon_squared']:.3f}): "
            f"size group explains about {ks['epsilon_squared'] * 100:.0f}% of rate variation.",
            ["Transactions from the same customer or style are not independent, so p-values are optimistic; "
             "treat this as exploratory evidence.",
             f"{fmt_int(len(other))} records with unmappable size labels "
             f"({', '.join(sorted(other['size'].dropna().unique()))}) are excluded."],
        )
        c1, c2 = st.columns([1.3, 1])
        with c1, ui.card("st-size"):
            ui.chart(ch.box(t["kw_size_sample"], "size_group", "rate", "Rate by size group", y_title="Rate",
                            order=["Standard", "Extended", "Free Size"], height=380), key="st_kw_size",
                     filename="rate_by_size_group")
        with c2, ui.card("st-size-table"):
            ui.table(t["kw_size_summary"], column_config={
                "size_group": "Size group",
                "transaction_count": st.column_config.NumberColumn("Transactions", format="%,d"),
                "unique_styles": st.column_config.NumberColumn("Styles", format="%,d"),
                "avg_rate": st.column_config.NumberColumn("Mean rate", format="%.0f"),
                "median_rate": st.column_config.NumberColumn("Median rate", format="%.0f")})
            pairs = t["kw_size_pairs"].rename(columns={"group_a": "Group A", "group_b": "Group B",
                                                       "p_adj": "p (Holm)", "significant": "Differs"})
            ui.table(pairs, column_config={"p (Holm)": st.column_config.NumberColumn(format="%.6f")})

# ===========================================================================
# Segmentation (fixed results)
# ===========================================================================
with tab_seg:
    ui.fixed_results_badge()
    res = ui.require_results("segmentation", "Segmentation results")
    if res:
        t, m = res
        prof = t["profile"].sort_values("total_gross_mean", ascending=False)
        cust_seg = t["customers"]
        n_cust = int(prof["customer_count"].sum())
        st.markdown(
            f"**Goal.** Group the {n_cust} customers by purchasing behaviour to support differentiated account "
            "management. **Method.** K-Means on five customer-level features (total gross amount, purchase "
            "records, distinct SKUs, distinct styles, active months), log-transformed and standardised; k chosen "
            "from k = 2…10 by silhouette.")
        ui.kpi_cards([
            {"label": "Chosen k", "value": str(len(prof))},
            {"label": "Silhouette", "value": f"{m['silhouette']:.3f}",
             "help": "Highest of k = 2…10; > 0.4 indicates reasonably separated groups."},
        ] + [{"label": f"{r['segment'].split(',')[0]} segment", "value": f"{int(r['customer_count'])} customers",
              "help": f"{r['segment']}: {r['customer_pct']:.1f}% of customers, {r['gross_share_pct']:.1f}% of gross amount."}
             for _, r in prof.iterrows()], columns=4)
        c1, c2 = st.columns(2)
        sw = t["sweep"]
        with c1:
            ui.chart(ch.line(sw, "k", "silhouette", "Silhouette score by k", y_title="Silhouette",
                             hover_format=".3f", x_title="Number of clusters (k)", height=300),
                     key="seg_sil", filename="silhouette_by_k")
        with c2:
            ui.chart(ch.line(sw, "k", "inertia", "Elbow: within-cluster sum of squares", y_title="Inertia",
                             hover_format=",.1f", x_title="Number of clusters (k)", height=300),
                     key="seg_elbow", filename="elbow")
        colors = th.color_map(prof["segment"])
        c1, c2 = st.columns([1.3, 1])
        with c1:
            ui.chart(ch.scatter(cust_seg, "purchase_frequency", "total_gross_amount",
                                "Customer value vs purchase frequency (log–log)", color="segment",
                                log_x=True, log_y=True, hover=["customer", "active_months"],
                                x_title="Purchase records", y_title="Total gross amount", color_map=colors,
                                height=400), key="seg_scatter", filename="segments_scatter")
        with c2:
            feats = {"total_gross_mean": "Gross amount", "purchase_frequency_mean": "Purchase records",
                     "sku_diversity_mean": "Distinct SKUs", "style_diversity_mean": "Distinct styles",
                     "active_months_mean": "Active months", "total_pieces_mean": "Pieces"}
            overall = {"total_gross_mean": cust_seg["total_gross_amount"].mean(),
                       "purchase_frequency_mean": cust_seg["purchase_frequency"].mean(),
                       "sku_diversity_mean": cust_seg["sku_diversity"].mean(),
                       "style_diversity_mean": cust_seg["style_diversity"].mean(),
                       "active_months_mean": cust_seg["active_months"].mean(),
                       "total_pieces_mean": cust_seg["total_pieces"].mean()}
            rel = prof.melt(id_vars="segment", value_vars=list(feats), var_name="feature", value_name="mean")
            rel["Relative to average"] = rel.apply(lambda r: r["mean"] / overall[r["feature"]], axis=1)
            rel["Feature"] = rel["feature"].map(feats)
            fig = ch.bar(rel, "Feature", "Relative to average", "Segment profile (× average customer)",
                         color="segment", value_format=".1f", color_map=colors, height=400)
            fig.add_hline(y=1, line_color=th.CONTEXT, line_width=1)
            # Two-line labels stay level, so they cannot run into the legend below.
            fig.update_xaxes(tickangle=0, tickvals=list(feats.values()),
                             ticktext=[v.replace(" ", "<br>") for v in feats.values()])
            fig.update_layout(legend_y=-0.2)
            ui.chart(fig, key="seg_profile", filename="segment_profile")
        ui.table(prof[["segment", "customer_count", "customer_pct", "gross_share_pct", "total_gross_mean",
                       "total_gross_median", "purchase_frequency_mean", "sku_diversity_mean",
                       "style_diversity_mean", "active_months_mean"]],
                 column_config={
                     "segment": "Segment", "customer_count": "Customers",
                     "customer_pct": st.column_config.NumberColumn("% customers", format="%.1f%%"),
                     "gross_share_pct": st.column_config.NumberColumn("% gross amount", format="%.1f%%"),
                     "total_gross_mean": st.column_config.NumberColumn("Mean gross", format="%,.0f"),
                     "total_gross_median": st.column_config.NumberColumn("Median gross", format="%,.0f"),
                     "purchase_frequency_mean": st.column_config.NumberColumn("Mean records", format="%.1f"),
                     "sku_diversity_mean": st.column_config.NumberColumn("Mean SKUs", format="%.1f"),
                     "style_diversity_mean": st.column_config.NumberColumn("Mean styles", format="%.1f"),
                     "active_months_mean": st.column_config.NumberColumn("Mean active months", format="%.2f")})
        st.caption("Find individual customers and their segment in the **Customer explorer** tab.")
        ui.note("Exploratory segmentation. SKU diversity counts only records with an SKU, so customers active "
                "mainly in April–May look less diverse. Most customers are active for only 1–2 of the 12 months, "
                "so a low value may reflect a short observation window rather than low loyalty. Silhouette "
                "favours k = 2; the notebook also inspected k = 6 (sizes below).", "limitation")
        with st.expander("Alternative: k = 6 cluster sizes"):
            ui.table(t["k6_sizes"], column_config={"cluster": "Cluster", "customers": "Customers"})

# ===========================================================================
# Forecasting (fixed results)
# ===========================================================================
with tab_fc:
    ui.fixed_results_badge()
    res = ui.require_results("forecasting", "Forecasting results")
    if res:
        t, m = res
        ref = (app_cache.reference() or {}).get("forecasting")
        series, ev, monthly = t["series"], t["evaluation"], t["monthly"]
        eval_months = sorted(ev["date"].unique())
        st.markdown(
            "**Goal.** Test whether monthly international gross sales can be forecast one month ahead. "
            f"**Method.** Expanding-window evaluation on the {m['n_months']} complete months "
            f"({fmt_month(series['date'].min())} – {fmt_month(series['date'].max())}): models are trained on the "
            f"first 6 months and forecast each following month ({fmt_month(eval_months[0])} – "
            f"{fmt_month(eval_months[-1])}), comparing a naive forecast, a 3-month moving average, simple "
            "exponential smoothing and Holt's linear trend.")
        summ = t["summary"].copy()
        best = summ.iloc[0]
        ui.note(f"Only {m['n_months']} monthly observations and a single annual cycle: results are exploratory "
                f"and must not be used for planning. The best model by MAE is **{best['model']}**.", "limitation")
        if ref:
            for metric, col in [("MAE", "MAE"), ("RMSE", "RMSE"), ("MAPE", "MAPE (%)")]:
                summ[f"Notebook {col}"] = summ["model"].map(ref[metric])
            summ["Matches notebook"] = (summ["MAE"] - summ["Notebook MAE"]).abs() < 0.006
        ui.kpi_cards([
            {"label": "Best model (MAE)", "value": best["model"]},
            {"label": "MAE", "value": fmt_compact(best["MAE"])},
            {"label": "MAPE", "value": fmt_pct(best["MAPE (%)"])},
            {"label": "ADF p-value", "value": f"{m['adf']['p_value']:.3f}",
             "help": "Augmented Dickey-Fuller test; p > 0.05 means stationarity cannot be established (with "
                     f"only {m['n_months']} points the test has little power)."},
        ])
        fig = go.Figure()
        fig.add_scatter(x=series["date"], y=series["monthly_gross_amount"], name="Actual", mode="lines+markers",
                        line=dict(color=th.INK, width=2.5), marker=dict(size=8))
        partial = monthly[~monthly["complete_month"]]
        fig.add_scatter(x=partial["date"], y=partial["monthly_gross_amount"], name="Partial month (excluded)",
                        mode="markers", marker=dict(color=th.CONTEXT, size=10, symbol="x"))
        fc_colors = th.color_map(ev["model"].unique())
        for name, g in ev.groupby("model"):
            fig.add_scatter(x=g["date"], y=g["predicted"], name=name, mode="lines+markers",
                            line=dict(color=fc_colors[name], width=2), marker=dict(size=8))
        fig.update_traces(hovertemplate="%{x|%b %Y}<br>%{y:,.0f}<extra>%{fullData.name}</extra>")
        ui.chart(ch.style(fig, "Actual vs one-step-ahead forecasts", height=420, y_title="Gross amount",
                          hovermode="x unified"), key="fc_chart", filename="forecasts")
        ui.card_title(f"Forecast accuracy ({fmt_month(eval_months[0])} – {fmt_month(eval_months[-1])})")
        cfg = {"model": "Model"}
        cfg |= {c_: st.column_config.NumberColumn(c_, format="%,.0f") for c_ in ["MAE", "RMSE", "Notebook MAE", "Notebook RMSE"]}
        cfg.update({c_: st.column_config.NumberColumn(c_, format="%.2f%%") for c_ in ["MAPE (%)", "Notebook MAPE (%)"]})
        ui.table(summ, column_config=cfg)
        if ref and not summ["Matches notebook"].all():
            st.caption(":material/sync_problem: SES and Holt use numerical optimisation; their errors differ "
                       "slightly from the notebook because of optimiser versions. The ranking of models is unchanged.")
        c1, c2 = st.columns(2)
        with c1:
            ape = ev.assign(Month=ev["date"].dt.strftime("%b %Y"))
            ui.chart(ch.bar(ape, "Month", "ape_pct", "Absolute % error by month", color="model", value_format=".0f",
                            y_title="APE (%)", height=360, color_map=fc_colors, text=False),
                     key="fc_ape", filename="forecast_errors")
        with c2:
            mom = monthly[monthly["complete_month"]].assign(Month=lambda x: x["date"].dt.strftime("%b %Y"))
            mom = mom.dropna(subset=["gross_amount_mom"])
            ui.chart(ch.bar(mom, "Month", "gross_amount_mom", "Month-over-month change in gross amount",
                            value_format=".0f", y_title="%", height=360, text_suffix="%"),
                     key="fc_mom", filename="mom_change")
        adf = m["adf"]
        swing = mom.loc[mom["gross_amount_mom"].abs().idxmax()] if len(mom) else None
        st.caption(f"ADF statistic {adf['statistic']:.3f} (critical values: "
                   + ", ".join(f"{k_} {v:.2f}" for k_, v in adf["critical_values"].items())
                   + f"), {adf['used_lags']} lags, {adf['n_obs']} observations used."
                   + (f" Large month-to-month swings (e.g. {swing['gross_amount_mom']:+.0f}% in {swing['Month']}) "
                      "dominate the errors." if swing is not None else ""))
