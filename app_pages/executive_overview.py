"""Executive overview — headline Amazon.in KPIs vs the previous period, trend,
outcome mix, automated insights, plus a snapshot of the other business
domains and of the offline statistical / ML findings."""
import streamlit as st

from src.analysis import amazon as am
from src.analysis import descriptive as d
from src.analysis import insights as ins
from src.analysis import wholesale as ws
from src.data import app_cache
from src.data.validation import metrics_vs_notebook
from src.utils.formatting import effect_label, fmt_compact, fmt_inr, fmt_int, fmt_num, fmt_pct, fmt_rate
from src.visualization import amazon_ui as aui
from src.visualization import charts as ch
from src.visualization import components as ui
from src.visualization import departments as dept

ctx = aui.amazon_context()
aui.header(ctx, dept.STORE_OPS,
           f"How the Amazon.in channel performed in {ctx.period.label()}: headline KPIs, the sales "
           "trend, where orders end up, and what stands out.",
           jump=[("Shift briefing", "briefing"), ("Categories and states", "mix"),
                 ("Other departments", "departments"), ("Analytics Lab", "lab")])
if not aui.has_rows(ctx):
    st.stop()

aui.kpi_strip(ctx, ["net_value", "orders", "aov", "cancel_rate", "return_rate"])

# ---------------------------------------------------------------------------
# Trend + outcome mix
# ---------------------------------------------------------------------------
left, right = st.columns([1.9, 1], gap="medium")
with left, ui.card("overview-trend"):
    title = st.container()
    with st.container(horizontal=True, horizontal_alignment="distribute"):
        c1, c2 = st.container(width="content"), st.container(width="content")
    metric = c1.segmented_control(
        "Metric", ["net_value", "orders", "aov", "cancel_rate"], default="net_value",
        format_func=am.SHORT_LABELS.get, key="ov_metric", label_visibility="collapsed")
    metric = metric or "net_value"
    freq = c2.segmented_control("Granularity", ["Daily", "Weekly", "Monthly"], default="Daily",
                                key="ov_freq", label_visibility="collapsed") or "Daily"
    tr = am.trend(ctx.cur, freq, ctx.period, ctx.partial_days)
    with title:
        ui.card_title(f"{am.METRIC_LABELS[metric]} · {freq.lower()}")
    ui.chart(ch.trend(tr, metric, am.METRIC_LABELS[metric], freq,
                      prefix="₹" if metric in am.CURRENCY_METRICS else "",
                      is_rate=metric in am.RATE_METRICS, height=330),
             key="ov_trend", filename="overview_trend")
    aui.partial_note(tr, freq)

with right, ui.card("overview-outcomes"):
    ui.card_title("Where orders end up")
    mix = am.outcome_mix(ctx.cur)
    ui.chart(ch.outcome_bars(mix, height=300), key="ov_outcomes", filename="order_outcomes")
    st.caption(f"Cancellations, returns and losses remove at least **{fmt_rate(ctx.k['value_lost_pct'])}** "
               f"of gross order value ({fmt_inr(ctx.k['gross_value'] - ctx.k['net_value'])}). "
               "'Shipped, untracked' = Amazon-fulfilled: the report never updates these after shipping.")

# ---------------------------------------------------------------------------
# Automated insights
# ---------------------------------------------------------------------------
ui.section("Shift briefing: what stands out",
           "Generated from the current selection with fixed rules; each item explains its calculation.",
           anchor="briefing")
insight_items = ins.amazon_insights(ctx.cur, ctx.k, ctx.period, ctx.cmp)
ui.insight_list(insight_items, columns=2, key_prefix="ov-ins")

# ---------------------------------------------------------------------------
# Categories and states
# ---------------------------------------------------------------------------
ui.section("Categories and states", anchor="mix")
c1, c2 = st.columns(2, gap="medium")
with c1, ui.card("overview-categories"):
    cat = am.metrics_by(ctx.cur, "category").sort_values("net_value", ascending=False)
    ui.card_title("Net order value by category")
    ui.chart(ch.bar(cat, "category", "net_value", horizontal=True, value_format=",.3s",
                    x_title="Net order value (₹)", height=320, text_suffix=""),
             key="ov_cat", filename="net_value_by_category")
    ui.page_link(dept.PRODUCTS.path, "Explore styles, sizes and stock")
with c2, ui.card("overview-states"):
    geo = am.metrics_by(ctx.cur, "state").sort_values("net_value", ascending=False).head(10)
    ui.card_title("Top 10 ship states by net order value")
    ui.chart(ch.bar(geo, "state", "net_value", horizontal=True, value_format=",.3s",
                    x_title="Net order value (₹)", height=320),
             key="ov_geo", filename="top_states")
    ui.page_link(dept.SALES.path, "Drill into states and cities")

# ---------------------------------------------------------------------------
# Other domains (not affected by Amazon filters)
# ---------------------------------------------------------------------------
ui.section("Other departments: beyond Amazon.in",
           "Snapshots of the other datasets. They are separate sources and are not affected by the "
           "Amazon filters.", anchor="departments")
intl = app_cache.international()
product = app_cache.dataset("product")
wk = ws.customer_kpis(intl)
cust = d.customer_summary(intl)
pk = d.product_kpis(product)
inv_cat = d.inventory_by(product, "category")
c1, c2, c3 = st.columns(3, gap="medium")
with c1, ui.card("beyond-wholesale"):
    ui.department_title(dept.CUSTOMERS, "International wholesale")
    st.metric("Gross amount", fmt_compact(wk["gross_amount"]), border=False,
              help=f"Sum of gross_amt after the documented de-duplication, "
                   f"{intl['date'].min():%b %Y} – {intl['date'].max():%b %Y}. "
                   "The source does not state a currency.")
    st.markdown(f"{fmt_int(wk['customers'])} customers · top 5 hold "
                f"**{fmt_pct(d.top_n_share(cust, 5), 1)}** of gross amount · "
                f"{fmt_rate(wk['repeat_share'])} bought in 2+ months.")
    ui.page_link(dept.CUSTOMERS.path, "Open wholesale customers")
with c2, ui.card("beyond-inventory"):
    ui.department_title(dept.PRODUCTS, "Inventory snapshot")
    st.metric("Recorded stock", fmt_int(pk["recorded_stock"]), border=False,
              help="Row-level sum of the stock snapshot (date not stated); not confirmed available inventory.")
    top3 = inv_cat.head(3)
    st.markdown(f"{fmt_int(pk['unique_skus'])} SKUs · {', '.join(top3['category'].str.title())} hold "
                f"**{fmt_pct(top3['stock_share_pct'].sum(), 1)}** of stock.")
    ui.page_link(dept.PRODUCTS.path, "Open inventory & stock coverage")
with c3, ui.card("beyond-finance"):
    ui.department_title(dept.BACK_OFFICE, "Finance & operations")
    rec = d.expense_reconciliation(app_cache.dataset("expense_detail"))
    received = app_cache.dataset("received_amount")["received_amount"].sum()
    st.metric("Net expense", fmt_int(rec["net_expense"]), border=False,
              help="Gross expense items minus the pending amount, from the small expense file.")
    st.markdown(f"Money received: **{fmt_int(received)}** · gross expense {fmt_int(rec['gross_expense'])} · "
                "small supporting files (description only).")
    ui.page_link(dept.BACK_OFFICE.path, "Open finance & operations")

# ---------------------------------------------------------------------------
# Offline analytical findings (fixed results)
# ---------------------------------------------------------------------------
ui.section("Analytics Lab: statistical and machine-learning findings",
           "Reproduced from the source notebook by the offline build. Effect sizes matter as much as "
           "p-values: with large samples, tiny differences become 'significant'.", anchor="lab")
ui.fixed_results_badge()
tab_stats, tab_ml = st.tabs([":material/functions: Hypothesis tests", ":material/model_training: ML experiments"])
with tab_stats:
    stat = ui.require_results("statistical", "Statistical results")
    if stat:
        stt, sm = stat
        rate = stt["chi2_row_pct"].set_index("Fulfilment")["1"]
        rows = [
            ("Amazon", "Fulfilment method vs cancellation", "Chi-square + Cramér's V",
             sm["chi2"]["reject_h0"], f"V = {sm['chi2']['cramers_v']:.4f}",
             effect_label(sm["chi2"]["cramers_v"], "cramers_v"),
             f"Merchant-fulfilled orders cancel more often ({rate['Merchant']:.1f}% vs "
             f"{rate['Amazon']:.1f}%), but the association is "
             f"{effect_label(sm['chi2']['cramers_v'], 'cramers_v')}."),
            ("Amazon", "Order amount across categories", "Kruskal-Wallis + Dunn (Holm)",
             sm["kw_amount"]["reject_h0"], f"ε² = {sm['kw_amount']['epsilon_squared']:.4f}",
             effect_label(sm["kw_amount"]["epsilon_squared"], "epsilon_squared"),
             f"Order amounts differ by category "
             f"({sm['kw_amount']['dunn_significant_pairs']}/{sm['kw_amount']['dunn_total_pairs']} pairs differ)."),
            ("International", "Purchase frequency vs average rate", "Spearman rank correlation",
             sm["spearman"]["reject_h0"], f"ρ = {sm['spearman']['rho']:.4f}",
             effect_label(sm["spearman"]["rho"], "rho"),
             "No evidence that frequent buyers pay different average rates." if not sm["spearman"]["reject_h0"]
             else "Frequent buyers pay systematically different average rates."),
            ("International", "Rate across size groups", "Kruskal-Wallis + Dunn (Holm)",
             sm["kw_size"]["reject_h0"], f"ε² = {sm['kw_size']['epsilon_squared']:.4f}",
             effect_label(sm["kw_size"]["epsilon_squared"], "epsilon_squared"),
             "Rates differ between Standard, Extended and Free sizes, but size explains "
             f"about {sm['kw_size']['epsilon_squared'] * 100:.0f}% of rate variation."),
        ]
        ui.card_grid([
            {"title": question, "body": takeaway, "footer": f"{dataset} · {test}", "key": f"stat-{i}",
             "badges": [("Significant" if sig else "Not significant", "green" if sig else "gray"),
                        (f"{effect} · {magnitude}", "blue")]}
            for i, (dataset, question, test, sig, effect, magnitude, takeaway) in enumerate(rows)
        ])
        l1, l2 = st.columns(2)
        with l1:
            ui.page_link(dept.SERVICE.path, "Amazon tests in detail")
        with l2:
            ui.page_link(dept.CUSTOMERS.path, "International tests in detail")
with tab_ml:
    ref = app_cache.reference() or {}
    ml_rows = []
    for bundle, label in [("cancellation_exp1", "Cancellation prediction — Exp 1"),
                          ("cancellation_exp11", "Cancellation prediction — Exp 1.1")]:
        res = app_cache.results(bundle)
        if res:
            t, m = res
            met = metrics_vs_notebook(t["metrics"], ref.get(bundle, {}).get("metrics"))
            best = met.sort_values("PR-AUC", ascending=False).iloc[0]
            ml_rows.append((label, "Amazon", f"{len(met)} classifiers · {m['eval_split']}",
                            f"Best PR-AUC {best['PR-AUC']:.3f} ({best['Model']}) vs a no-skill "
                            f"baseline of {m['positive_rate']:.3f}; ROC-AUC range "
                            f"{met['ROC-AUC'].min():.2f}–{met['ROC-AUC'].max():.2f}.",
                            "Weak signal. Not usable for operational decisions."))
    seg = app_cache.results("segmentation")
    if seg:
        st_, sm_ = seg
        sizes = st_["profile"].set_index("segment")["customer_count"]
        ml_rows.append(("Customer segmentation", "International", "K-Means, k = 2",
                        f"Silhouette {sm_['silhouette']:.3f}; segments of "
                        + " / ".join(fmt_int(v) for v in sizes.values) + " customers.",
                        f"Exploratory; {fmt_int(sizes.sum())} customers, short observation window."))
    fc = app_cache.results("forecasting")
    if fc:
        ft, fm = fc
        best = ft["summary"].iloc[0]
        ml_rows.append(("Sales forecasting", "International", "Naive, MA(3), SES, Holt",
                        f"Best MAE {fmt_compact(best['MAE'])} ({best['model']}), MAPE {fmt_num(best['MAPE (%)'])}%.",
                        f"Only {fm['n_months']} complete months; exploratory only."))
    pc = app_cache.results("pricing_clustering")
    if pc:
        pt, pm = pc
        ml_rows.append(("Product price segmentation", "May-2022 pricing", "K-Means, k = 5",
                        f"Silhouette {pm['silhouette']:.3f}; {fmt_int(len(pt['products']))} SKUs.",
                        "Descriptive pricing groups; not margins or profitability."))
    if ml_rows:
        ui.card_grid([
            {"title": name, "body": result, "footer": f"Limitation: {limitation}", "key": f"ml-{i}",
             "badges": [(data, "violet"), (approach, "gray")]}
            for i, (name, data, approach, result, limitation) in enumerate(ml_rows)
        ], columns=2)
    else:
        ui.require_results("cancellation_exp1", "Model results")

# ---------------------------------------------------------------------------
with st.expander("Data notes that affect every page", icon=":material/info:"):
    amz_all = ctx.base
    intl_full = app_cache.dataset("international_full")
    st.markdown(
        f"- **Amazon:** {fmt_int(amz_all['amount'].isna().sum())} order lines have no Amount "
        f"({fmt_rate(amz_all.loc[amz_all['amount'].isna(), 'is_cancelled'].mean())} of them cancelled). "
        f"Orders can span several lines ({fmt_int(len(amz_all))} lines, {fmt_int(amz_all['order_id'].nunique())} "
        "orders). Gross value includes cancelled and returned lines; net value excludes them.\n"
        "- **Outcomes:** the report tracks deliveries and returns only for Merchant-fulfilled orders. "
        "Amazon-fulfilled orders stop at 'Shipped', so the return rate covers tracked orders only and net "
        "value is an upper bound.\n"
        f"- **International:** {fmt_int(len(intl_full) - len(intl))} repeated rows (same date, customer, "
        "style, SKU, size) were removed under a documented assumption; there is no transaction ID.\n"
        f"- **Inventory:** a single stock snapshot; {fmt_int(product['sku'].isna().sum())} rows lack an SKU "
        f"and {d.duplicated_skus(product)['sku_standardized'].nunique()} SKUs appear twice with different "
        "attributes. They are kept, not merged.\n"
        "- **Joins:** the notebook analyses each dataset separately. The only cross-dataset view here is "
        "the exploratory *stock vs demand* tab, which matches Amazon SKUs to the inventory snapshot."
    )
