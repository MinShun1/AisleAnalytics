"""Product intelligence — which categories, styles and SKUs drive the
Amazon.in channel, size curves, concentration, the inventory snapshot, an
exploratory stock-vs-demand view and the price segmentation (K-Means)."""
import streamlit as st

from src.analysis import amazon as am
from src.analysis import descriptive as d
from src.config import AMAZON_SIZE_ORDER, INVENTORY_SIZE_ORDER
from src.data import app_cache
from src.utils.formatting import fmt_inr, fmt_int, fmt_num, fmt_pct, fmt_rate
from src.visualization import amazon_ui as aui
from src.visualization import charts as ch
from src.visualization import components as ui
from src.visualization import departments as dept
from src.visualization import theme as th

ctx = aui.amazon_context()
aui.header(ctx, dept.PRODUCTS,
           "Which categories, styles and SKUs drive sales, how demand spreads across sizes, and how "
           "sales relate to the recorded inventory and pricing.")

CFG_MONEY = lambda label: st.column_config.NumberColumn(label, format="₹%,.0f")  # noqa: E731
PCT = lambda label: st.column_config.NumberColumn(label, format="percent")       # noqa: E731

tab_perf, tab_inv, tab_cover, tab_price = st.tabs([
    ":material/leaderboard: Product performance", ":material/inventory_2: Inventory snapshot",
    ":material/compare_arrows: Stock vs demand", ":material/scatter_plot: Price segmentation"])

# ===========================================================================
# Product performance (Amazon, follows the control bar)
# ===========================================================================
with tab_perf:
    if aui.has_rows(ctx):
        curve = am.concentration_curve(ctx.cur, "sku")
        n80, frac80 = am.items_for_share(curve, 0.8)
        lb_all = am.style_leaderboard(ctx.cur)
        top10 = lb_all.head(10)["net_value"].sum() / lb_all["net_value"].sum() if len(lb_all) else float("nan")
        ui.kpi_cards([
            {"label": "Styles sold", "value": fmt_int(ctx.k["styles"]),
             "help": "Distinct styles with at least one order line."},
            {"label": "SKUs sold", "value": fmt_int(ctx.k["skus"]),
             "help": "Distinct SKUs (style × size) with at least one order line."},
            {"label": "Top-10 style share", "value": fmt_rate(top10),
             "help": "Share of net order value from the 10 best-selling styles."},
            {"label": "SKUs for 80% of value", "value": fmt_rate(frac80),
             "help": f"{n80:,} of {len(curve):,} SKUs with net sales generate 80% of net value."},
        ], columns=4, lead=True)

        # ---- category focus (click a bar or use the pills) -------------------
        cat = am.metrics_by(ctx.cur, "category").sort_values("net_value", ascending=False)
        cats = cat["category"].tolist()
        st.session_state.setdefault("pi_cat", None)
        if st.session_state["pi_cat"] not in cats:
            st.session_state["pi_cat"] = None
        c1, c2 = st.columns([1, 1.25], gap="medium")
        with c1, ui.card("pi-categories"):
            ui.card_title("Net order value by category", "click a bar to focus")
            ui.drill_chart(ch.bar(cat, "category", "net_value", horizontal=True, value_format=",.3s",
                                  x_title="Net order value (₹)", height=340,
                                  highlight=st.session_state["pi_cat"]),
                           key="pi_cat_chart", state_key="pi_cat", filename="categories")
        with c2, ui.card("pi-sizecurve"):
            curve_tbl = am.size_curve(ctx.cur, AMAZON_SIZE_ORDER)
            ui.card_title("Size curve", "share of units sold within each category")
            if curve_tbl.empty:
                st.caption("No category reaches 100 units in this selection.")
            else:
                ui.chart(ch.heatmap(curve_tbl, None, fmt=".0f", text_scale=100, suffix="%",
                                    height=340, colorbar_title="% units", zmin=0),
                         key="pi_sizecurve", filename="size_curve")
                st.caption("Read across a row: where a category's demand sits by size. Useful for "
                           "buying and replenishment ratios. Categories under 100 units are left out.")

        # ---- leaderboard -------------------------------------------------------
        ui.section("Style leaderboard",
                   "Search, sort any column, and select a row to open the style's detail.")
        c1, c2 = st.columns([1.9, 1], gap="medium")
        c1.pills("Category focus", cats, key="pi_cat", selection_mode="single",
                 help="Filters the leaderboard below. Click again to clear.")
        focus = st.session_state["pi_cat"]
        q = c2.text_input("Search style or SKU", key="pi_search", placeholder="e.g. JNE3797 or SET268",
                          icon=":material/search:")
        lb = lb_all if not focus else lb_all[lb_all["category"] == focus]
        if q:
            ql = q.strip().upper()
            styles_with_sku = set(ctx.cur.loc[ctx.cur["sku"].str.contains(ql, na=False, regex=False), "style"])
            lb = lb[lb["style"].str.upper().str.contains(ql, na=False, regex=False) | lb["style"].isin(styles_with_sku)]
        lb = lb.reset_index(drop=True)
        st.caption(f"{fmt_int(len(lb))} style{'' if len(lb) == 1 else 's'}" + (f" in {focus}" if focus else "")
                   + (f" matching '{q}'" if q else "") + " · ranked by net order value.")
        sel_event = ui.table(
            lb[["rank", "style", "category", "skus", "orders", "units", "net_value", "net_share", "aov",
                "cancel_rate", "return_rate"]],
            column_config={"rank": st.column_config.NumberColumn("#", width="small"), "style": "Style",
                           "category": "Category", "skus": "SKUs",
                           "orders": st.column_config.NumberColumn("Orders", format="%,d"),
                           "units": st.column_config.NumberColumn("Units", format="%,d"),
                           "net_value": CFG_MONEY("Net value"),
                           "net_share": st.column_config.ProgressColumn("Share of net", format="percent",
                                                                        min_value=0.0,
                                                                        max_value=float(max(lb_all["net_share"].max(), 0.01))),
                           "aov": CFG_MONEY("AOV"), "cancel_rate": PCT("Cancel rate"),
                           "return_rate": PCT("Return rate")},
            height=380, key=ui.rows_key("pi_leaderboard", lb["style"]), selectable=True)
        ui.download_csv(lb, "style_leaderboard.csv", key="pi_lb_csv")

        row = ui.selected_row(sel_event)
        if row is not None and row < len(lb):
            style = lb.loc[row, "style"]
            sub = ctx.cur[ctx.cur["style"] == style]
            sk = am.kpis(sub)
            with ui.card("pi-style-detail"):
                st.markdown(f"#### :material/checkroom: {style} · {lb.loc[row, 'category']}")
                k = st.columns(5)
                k[0].metric("Net value", fmt_inr(sk["net_value"]))
                k[1].metric("Units", fmt_int(sk["units"]))
                k[2].metric("Orders", fmt_int(sk["orders"]))
                k[3].metric("Cancel rate", fmt_rate(sk["cancel_rate"]),
                            delta=f"{(sk['cancel_rate'] - ctx.k['cancel_rate']) * 100:+.1f} pp vs all",
                            delta_color="inverse")
                k[4].metric("Return rate", fmt_rate(sk["return_rate"]))
                c1, c2 = st.columns([1.4, 1])
                with c1:
                    wk = am.trend(sub, "Weekly", ctx.period, ctx.partial_days)
                    ui.chart(ch.style(ch.trend(wk, "units", "Units", "Weekly"), "Units by week", 260, legend=False),
                             key="pi_style_trend", filename=f"{style}_weekly_units")
                with c2:
                    sizes = am.metrics_by(sub, "size")
                    sizes["order"] = sizes["size"].map({s: i for i, s in enumerate(AMAZON_SIZE_ORDER)})
                    sizes = sizes.sort_values("order")
                    ui.chart(ch.bar(sizes, "size", "units", "Units by size", height=260),
                             key="pi_style_sizes", filename=f"{style}_sizes")
                inv = app_cache.inventory_by_sku()
                skus = am.metrics_by(sub, "sku").merge(inv[["sku", "stock"]], on="sku", how="left")
                daily_units = (skus["units"] / ctx.period.days).astype(float).replace(0, float("nan"))
                skus["days_of_cover"] = skus["stock"].astype(float) / daily_units
                ui.table(skus.sort_values("units", ascending=False)[
                    ["sku", "orders", "units", "net_value", "cancel_rate", "stock", "days_of_cover"]],
                    column_config={"sku": "SKU", "net_value": CFG_MONEY("Net value"),
                                   "orders": st.column_config.NumberColumn("Orders", format="%,d"),
                                   "units": st.column_config.NumberColumn("Units", format="%,d"),
                                   "cancel_rate": PCT("Cancel rate"),
                                   "stock": st.column_config.NumberColumn("Stock (snapshot)", format="%,d"),
                                   "days_of_cover": st.column_config.NumberColumn("Days of cover", format="%.0f")})
                st.caption("Stock comes from the inventory snapshot (date not stated); days of cover = "
                           "stock ÷ average daily units in the selected period. Exploratory.")
        else:
            st.caption(":material/touch_app: Select a row to see the style's weekly trend, size mix and "
                       "SKU-level stock cover.")

        # ---- concentration -----------------------------------------------------
        ui.section("Revenue concentration")
        c1, c2 = st.columns([1.3, 1], gap="medium")
        with c1, ui.card("pi-pareto"):
            ui.chart(ch.cumulative_share(curve, "item_pct", item_label="SKUs", height=320),
                     key="pi_pareto", filename="sku_pareto")
        with c2, ui.card("pi-pareto-text"):
            st.markdown(f"**{fmt_rate(frac80)} of SKUs generate 80% of net value** "
                        f"({fmt_int(n80)} of {fmt_int(len(curve))}).")
            st.markdown(f"The top 10 styles alone hold **{fmt_rate(top10)}**. "
                        f"{fmt_int((lb_all['net_value'] <= 0).sum())} styles had orders but no net "
                        "value in the selection (every line cancelled, returned or without an Amount).")
            st.caption("A steep curve means assortment decisions (depth on winners, pruning of the "
                       "tail) have outsized impact. Based on net value.")

# ===========================================================================
# Inventory snapshot (separate dataset with its own filters)
# ===========================================================================
with tab_inv:
    product = app_cache.dataset("product")
    st.caption("Source: *Sale Report* inventory snapshot (snapshot date not stated). Its own filters "
               "below; the Amazon filters in the control bar do not apply here.")
    f1, f2, f3, f4 = st.columns([1, 1, 1, 0.8], vertical_alignment="bottom")
    f_cat = f1.multiselect("Category", sorted(product["category"].dropna().unique()), key="inv_cat",
                           placeholder="All")
    f_size = f2.multiselect("Size", [s for s in INVENTORY_SIZE_ORDER if s in set(product["size"].dropna())],
                            key="inv_size", placeholder="All")
    f_color = f3.multiselect("Colour", sorted(product["color"].dropna().unique()), key="inv_color",
                             placeholder="All")
    stock_only = f4.toggle("Stock > 0 only", key="inv_instock")
    prod = product
    if f_cat:
        prod = prod[prod["category"].isin(f_cat)]
    if f_size:
        prod = prod[prod["size"].isin(f_size)]
    if f_color:
        prod = prod[prod["color"].isin(f_color)]
    if stock_only:
        prod = prod[prod["stock"] > 0]
    ui.filter_chips([(n, ", ".join(v)) for n, v in [("Category", f_cat), ("Size", f_size), ("Colour", f_color)] if v]
                    + ([("Stock", "> 0")] if stock_only else []), len(prod), len(product), "inventory rows")
    if ui.has_rows(prod, "the inventory filters", key="inventory"):
        k = d.product_kpis(prod)
        ui.kpi_cards([
            {"label": "Recorded stock", "value": fmt_int(k["recorded_stock"]),
             "help": "Row-level sum of the stock snapshot. Not confirmed available inventory."},
            {"label": "SKUs", "value": fmt_int(k["unique_skus"])},
            {"label": "Designs", "value": fmt_int(k["unique_designs"])},
            {"label": "Zero-stock rows", "value": fmt_int(k["zero_stock_rows"]),
             "help": f"Median stock per row {fmt_num(k['median_stock'], 0)}, mean {fmt_num(k['mean_stock'], 1)} "
                     "(right-skewed)."},
        ], columns=4, lead=True)
        cat_inv = d.inventory_by(prod, "category")
        c1, c2 = st.columns([1.3, 1], gap="medium")
        with c1, ui.card("inv-cat"):
            ui.chart(ch.bar(cat_inv.head(15).assign(category=lambda x: x["category"].str.title()),
                            "category", "total_stock", "Recorded stock by category (top 15)",
                            horizontal=True, x_title="Units", height=420), key="inv_cat_chart",
                     filename="stock_by_category")
        with c2, ui.card("inv-cat-table"):
            top3 = cat_inv.head(3)
            st.markdown(f"**{', '.join(top3['category'].str.title())}** hold "
                        f"**{fmt_pct(top3['stock_share_pct'].sum(), 1)}** of recorded stock.")
            ui.table(cat_inv[["category", "records", "total_stock", "stock_share_pct", "zero_stock_rows"]],
                     column_config={"category": "Category", "records": "Rows",
                                    "total_stock": st.column_config.NumberColumn("Stock", format="%,d"),
                                    "stock_share_pct": st.column_config.NumberColumn("Share", format="%.1f%%"),
                                    "zero_stock_rows": "Zero-stock rows"}, height=370)
        c1, c2 = st.columns(2, gap="medium")
        with c1, ui.card("inv-size"):
            size = d.inventory_by(prod, "size")
            size["order"] = size["size"].map({s: i for i, s in enumerate(INVENTORY_SIZE_ORDER)})
            ui.chart(ch.bar(size.sort_values("order"), "size", "total_stock", "Recorded stock by size",
                            y_title="Units", height=400), key="inv_size_chart", filename="stock_by_size")
        with c2, ui.card("inv-color"):
            color = d.inventory_by(prod, "color").head(15)
            ui.chart(ch.bar(color.assign(color=lambda x: x["color"].str.title()), "color", "total_stock",
                            "Top 15 colours by recorded stock", horizontal=True, x_title="Units", height=400),
                     key="inv_color_chart", filename="stock_by_colour")
        c1, c2 = st.columns(2, gap="medium")
        with c1, ui.card("inv-hist"):
            ui.chart(ch.histogram(prod["stock"], "Stock per inventory row", "Units in stock", nbins=60,
                                  log_y=True, height=360), key="inv_hist", filename="stock_distribution")
            st.caption("Log scale: most rows hold a few units; a small number hold hundreds.")
        with c2, ui.card("inv-designs"):
            designs = d.design_summary(prod).head(15)
            ui.chart(ch.bar(designs, "design_no.", "total_stock", "Stock of the 15 designs with most SKU variants",
                            horizontal=True, x_title="Units", height=400,
                            custom_hover="%{y}<br>%{x:,} units<extra></extra>"),
                     key="inv_designs", filename="designs")
        ui.download_csv(prod, "inventory_filtered.csv", label="Download filtered inventory (CSV)", key="inv_csv")
        with st.expander("Data quality: SKU and attribute issues (rows are kept, not merged)", icon=":material/rule:"):
            dup = d.duplicated_skus(product)
            st.markdown(f"**{dup['sku_standardized'].nunique()} SKUs appear twice** with different design "
                        "numbers, colours or stock. The correct row cannot be determined, so both are kept.")
            ui.table(dup[["sku", "design_no.", "stock", "category", "size", "color"]])
            missing = product[product["sku_standardized"].isna()]
            st.markdown(f"**{fmt_int(len(missing))} rows have no SKU**, holding {fmt_int(missing['stock'].sum())} "
                        f"units ({fmt_int(missing['stock'].eq(0).sum())} with zero stock). They are not "
                        "assigned SKUs by guesswork.")
            ui.table(d.missing_sku_summary(product), height=240)
            rep = d.repeated_attribute_combinations(product)
            n_rep = product.duplicated(subset=["design_no.", "category", "size", "color"]).sum()
            st.markdown(f"**{fmt_int(n_rep)} repeated design/category/size/colour combinations** that are not "
                        "exact duplicates (they differ in SKU or stock).")
            ui.table(rep[["sku", "design_no.", "category", "size", "color", "stock"]], height=240)

# ===========================================================================
# Stock vs demand (exploratory join)
# ===========================================================================
with tab_cover:
    ui.note("**Exploratory cross-dataset view.** Amazon SKUs are matched exactly to the inventory "
            "snapshot. The snapshot date is not stated, so 'days of cover' assumes the snapshot "
            "reflects stock at the end of the selected period. Use it to spot candidates for review, "
            "not as a replenishment plan.", "limitation")
    if aui.has_rows(ctx, key="cover"):
        inv = app_cache.inventory_by_sku()
        low_days = st.slider("Low-cover threshold (days)", 7, 60, 14, 1, key="sc_days")
        cov = am.stock_coverage(ctx.cur, inv, ctx.period, low_cover_days=low_days)
        matched = cov["stock"].notna()
        unsold = am.unsold_inventory(ctx.cur, inv)
        flag_counts = cov["coverage_flag"].value_counts()
        ui.kpi_cards([
            {"label": "SKUs matched to inventory", "value": fmt_rate(matched.mean()),
             "help": f"{fmt_int(matched.sum())} of {fmt_int(len(cov))} SKUs sold; "
                     f"{fmt_rate(cov.loc[matched, 'units'].sum() / max(cov['units'].sum(), 1))} of units."},
            {"label": "Selling, zero stock", "value": fmt_int(flag_counts.get("Selling, zero stock", 0)),
             "help": "SKUs that sold in the period but have zero units in the snapshot."},
            {"label": f"Under {low_days} days cover", "value": fmt_int(flag_counts.get(f"Under {low_days} days cover", 0)),
             "help": "Stock ÷ average daily units below the threshold."},
            {"label": "Stocked, not sold", "value": fmt_int(len(unsold)),
             "help": f"Inventory SKUs with stock but no Amazon order line in the selection "
                     f"({fmt_int(unsold['stock'].sum())} units)."},
        ], columns=4)
        c1, c2 = st.columns([1, 1.6], gap="medium")
        with c1, ui.card("sc-flags"):
            fc = flag_counts.rename_axis("flag").reset_index(name="skus")
            ui.chart(ch.bar(fc, "flag", "skus", "SKUs by coverage status", horizontal=True, height=400,
                            x_title="SKUs"), key="sc_flags", filename="coverage_flags")
        with c2, ui.card("sc-table"):
            pick = st.multiselect("Show", list(flag_counts.index), default=[f for f in ["Selling, zero stock",
                                  f"Under {low_days} days cover"] if f in flag_counts.index],
                                  key="sc_pick", placeholder="All statuses")
            view = cov if not pick else cov[cov["coverage_flag"].isin(pick)]
            ui.table(view[["sku", "style", "category", "units", "net_value", "stock", "days_of_cover",
                           "coverage_flag"]],
                     column_config={"sku": "SKU", "style": "Style", "category": "Category",
                                    "units": st.column_config.NumberColumn("Units sold", format="%,d"),
                                    "net_value": CFG_MONEY("Net value"),
                                    "stock": st.column_config.NumberColumn("Stock", format="%,d"),
                                    "days_of_cover": st.column_config.NumberColumn("Days of cover", format="%.0f"),
                                    "coverage_flag": "Status"}, height=300)
            ui.download_csv(view, "stock_coverage.csv", key="sc_csv")
        with st.expander("Stocked but not sold in the selection", icon=":material/inventory:"):
            ui.table(unsold.head(500), column_config={"sku": "SKU", "stock": st.column_config.NumberColumn("Stock", format="%,d"),
                                                      "inv_category": "Category", "inv_color": "Colour"}, height=300)

# ===========================================================================
# Price segmentation (fixed results)
# ===========================================================================
with tab_price:
    ui.fixed_results_badge()
    res = ui.require_results("pricing_clustering", "Clustering results")
    if res:
        t, m = res
        prof = t["profile"].sort_values("cluster")
        products = t["products"]
        labels = prof.set_index("cluster")["cluster_label"].to_dict()
        colors = th.color_map(prof["cluster_label"])
        sweep = t["sweep"].set_index("k")
        st.markdown(
            "**Goal.** Group products with similar pricing structures to support pricing-consistency "
            f"monitoring. **Data.** The May-2022 pricing file, limited to the {fmt_int(len(products))} SKUs "
            "priced on all eight marketplaces. **Features.** Final MRP (log), transfer-price-to-MRP ratio "
            "and the coefficient of variation of marketplace prices (log), standardised. **Method.** "
            "K-Means for k = 2…10 compared with silhouette and Davies-Bouldin; k = 5 chosen.")
        best_sil_k = int(sweep["silhouette"].idxmax())
        ui.kpi_cards([
            {"label": "Chosen k", "value": "5"},
            {"label": "Silhouette", "value": f"{m['silhouette']:.3f}",
             "help": f"Highest silhouette is at k = {best_sil_k} ({sweep.loc[best_sil_k, 'silhouette']:.3f}); "
                     "k = 5 was preferred in the notebook as more parsimonious with a better Davies-Bouldin index."},
            {"label": "Davies-Bouldin", "value": f"{m['davies_bouldin']:.3f}", "help": "Lower is better."},
            {"label": "PCA variance shown", "value": fmt_pct(sum(m["pca_explained"]) * 100, 1),
             "help": "Share of feature variance captured by the 2-D projection below."},
        ])
        c1, c2 = st.columns(2, gap="medium")
        with c1, ui.card("pc-sweep"):
            long = t["sweep"].melt(id_vars="k", value_vars=["silhouette", "davies_bouldin"],
                                   var_name="Index", value_name="Score")
            long["Index"] = long["Index"].map({"silhouette": "Silhouette (higher better)",
                                               "davies_bouldin": "Davies-Bouldin (lower better)"})
            fig = ch.line(long, "k", "Score", "Cluster quality by k", y_title="Score", color="Index",
                          hover_format=".3f", x_title="Number of clusters (k)", height=320)
            fig.add_vline(x=5, line_color=th.CONTEXT, line_width=1, annotation_text="k = 5")
            ui.chart(fig, key="pc_sweep", filename="cluster_quality")
        with c2, ui.card("pc-sizes"):
            ui.chart(ch.bar(prof.assign(label=prof["cluster_label"]), "label", "product_count",
                            "Products per segment", horizontal=True, x_title="SKUs", height=320),
                     key="pc_sizes", filename="segment_sizes")
        c1, c2 = st.columns([1.3, 1], gap="medium")
        with c1, ui.card("pc-pca"):
            ui.chart(ch.scatter(products, "PC1", "PC2", "Segments in 2-D (PCA projection)",
                                color="cluster_label", color_map=colors,
                                hover=["sku_standardized", "category", "final_mrp", "tp_to_mrp_ratio"],
                                height=420, opacity=0.75, symbols=True), key="pc_pca", filename="pca_segments")
            st.caption("Segments differ by colour and marker shape. Hover a point for the product.")
        with c2, ui.card("pc-mix"):
            cp = t["category_pct"].set_index("cluster")
            cp.index = [labels[i] for i in cp.index]
            cp = cp.rename(columns={"Nill": "None ('Nill')"})
            ui.chart(ch.heatmap(cp / 100, "Category mix per segment (% of segment)", fmt=".0f",
                                text_scale=100, suffix="%", height=420, colorbar_title="share"),
                     key="pc_mix", filename="segment_category_mix")
        feature = st.segmented_control("Compare segments on", ["Final MRP", "TP-to-MRP ratio",
                                       "Marketplace price CV (%)"], default="Final MRP", key="clu_feature")
        fcol = {"Final MRP": "final_mrp", "TP-to-MRP ratio": "tp_to_mrp_ratio",
                "Marketplace price CV (%)": "marketplace_price_cv"}[feature or "Final MRP"]
        ui.chart(ch.box(products, "cluster_label", fcol, f"{feature or 'Final MRP'} by segment",
                        y_title=feature, order=prof["cluster_label"].tolist(), height=360),
                 key="pc_box", filename="segment_feature")
        ui.table(prof[["cluster_label", "product_count", "pct", "avg_final_mrp", "median_final_mrp",
                       "avg_tp", "avg_tp_ratio", "avg_marketplace_cv"]],
                 column_config={"cluster_label": "Segment", "product_count": "SKUs",
                                "pct": st.column_config.NumberColumn("Share", format="%.1f%%"),
                                "avg_final_mrp": CFG_MONEY("Mean final MRP"),
                                "median_final_mrp": CFG_MONEY("Median final MRP"),
                                "avg_tp": CFG_MONEY("Mean TP"),
                                "avg_tp_ratio": st.column_config.NumberColumn("Mean TP/MRP", format="%.3f"),
                                "avg_marketplace_cv": st.column_config.NumberColumn("Mean price CV", format="%.2f%%")})
        # Segment descriptions computed from the profile (not hard-coded numbers).
        p = prof.set_index("cluster_label")
        top_cat = (t["category_pct"].set_index("cluster").idxmax(axis=1)
                   .rename(index=labels).replace("Nill", "products without a category ('Nill')").to_dict())
        desc = {
            "Standard Mid-Price Products": "Moderate MRP, low TP-to-MRP ratio, near-identical prices across marketplaces.",
            "High TP-to-MRP Ratio Products": "Transfer price is a much larger share of MRP than in other groups.",
            "Marketplace Price-Variation Products": "The group whose price differs most across marketplaces.",
            "Non-Standard Pricing Products": "A handful of SKUs with TP close to or above MRP.",
            "Premium Price Products": "The highest MRPs in the catalogue.",
        }
        ui.card_grid([
            {"title": lab, "key": f"seg-{i}",
             "body": f"{desc.get(lab, '')} Mean MRP ₹{p.loc[lab, 'avg_final_mrp']:,.0f} · TP/MRP "
                     f"{p.loc[lab, 'avg_tp_ratio']:.2f} · price CV {p.loc[lab, 'avg_marketplace_cv']:.1f}% · "
                     f"{int(p.loc[lab, 'product_count'])} SKUs · mostly {top_cat.get(lab, '—')}."}
            for i, lab in enumerate(prof["cluster_label"])
        ], columns=3)
        with st.expander("The 'Non-Standard Pricing' SKUs"):
            ns = [c for c, lab in labels.items() if lab == "Non-Standard Pricing Products"]
            ui.table(products[products["cluster"].isin(ns)][
                ["sku_standardized", "category", "tp", "final_mrp", "tp_to_mrp_ratio", "marketplace_price_cv"]]
                .sort_values("tp_to_mrp_ratio", ascending=False))
        ui.note("These are data-driven pricing groups, not business categories. What TP stands for is unclear: "
                "the notebook reads it as transfer price, the Kaggle page as a third-party platform price. The "
                "segments therefore say nothing about margins or profitability. They come from "
                "the pricing file and are not joined to stock.", "limitation")
