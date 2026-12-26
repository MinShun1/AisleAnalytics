"""Orders & cancellations — outcome mix, cancellation / return drivers with
confidence intervals, rate trends, the notebook's hypothesis tests and the
two cancellation-prediction experiments."""
import numpy as np
import pandas as pd
import streamlit as st

from src.analysis import amazon as am
from src.config import DEFAULT_MIN_ORDERS, WEEKDAYS
from src.data import app_cache
from src.data.validation import METRIC_COLS, metrics_vs_notebook
from src.utils.formatting import effect_label, fmt_date, fmt_int, fmt_num, fmt_p, fmt_pct, fmt_rate
from src.visualization import amazon_ui as aui
from src.visualization import charts as ch
from src.visualization import components as ui
from src.visualization import departments as dept
from src.visualization import theme as th

ctx = aui.amazon_context()
aui.header(ctx, dept.SERVICE,
           "Where orders end up, which segments cancel or return more than average (with uncertainty), "
           "the statistical evidence, and whether cancellations can be predicted.")

tab_out, tab_stat, tab_pred = st.tabs([":material/donut_small: Outcomes & drivers",
                                       ":material/science: Analytics Lab · Statistical evidence",
                                       ":material/model_training: Analytics Lab · Cancellation risk models"])

# ===========================================================================
# Outcomes & drivers (follows the control bar)
# ===========================================================================
with tab_out:
    if aui.has_rows(ctx):
        mix = am.outcome_mix(ctx.cur)
        pending = int(mix.loc[mix["outcome"] == "Pending", "orders"].sum())
        delivered = int(mix.loc[mix["outcome"] == "Delivered", "orders"].sum())
        aui.kpi_strip(ctx, ["orders", "cancel_rate", "return_rate"], sparklines=False, extra=[
            {"label": "Delivered (tracked)", "value": fmt_rate(delivered / ctx.k["tracked_orders"]
                                                               if ctx.k["tracked_orders"] else np.nan),
             "help": f"Delivered ÷ {fmt_int(ctx.k['tracked_orders'])} shipped orders with delivery "
                     "tracking (Merchant-fulfilled only)."},
            {"label": "Pending orders", "value": fmt_int(pending),
             "help": "Pending, waiting for pick-up or not yet shipped at report time."},
        ])

        c1, c2 = st.columns([1, 1.15], gap="medium")
        with c1, ui.card("oc-outcomes"):
            ui.card_title("Orders by outcome")
            ui.chart(ch.outcome_bars(mix, height=300), key="oc_outcomes", filename="order_outcomes")
        with c2, ui.card("oc-status"):
            ui.card_title("Raw status → outcome mapping")
            ui.table(am.status_table(ctx.cur), column_config={
                "status": "Status in report", "outcome": "Outcome",
                "orders": st.column_config.NumberColumn("Orders", format="%,d"),
                "lines": st.column_config.NumberColumn("Lines", format="%,d")}, height=300)

        # ---- drivers ---------------------------------------------------------
        ui.section("What drives cancellations and returns?",
                   "Rates per segment with 95% Wilson confidence intervals. Segments below the minimum "
                   "volume are hidden because their rates are too noisy to rank.")
        DIMS = {"category": "Category", "size": "Size", "state": "Ship state", "fulfilment": "Fulfilment",
                "service_level": "Service level", "customer_type": "Customer type", "weekday": "Weekday",
                "sales_channel": "Sales channel"}
        c1, c2, c3 = st.columns([1, 1.2, 1.3], vertical_alignment="bottom")
        rate_kind = c1.segmented_control("Rate", ["Cancellation", "Return"], default="Cancellation",
                                         key="oc_rate") or "Cancellation"
        dim = c2.selectbox("Segment by", list(DIMS), format_func=DIMS.get, key="oc_dim")
        min_n = c3.slider("Minimum orders per segment", 20, 2000, DEFAULT_MIN_ORDERS, 20, key="oc_min")
        is_cancel = rate_kind == "Cancellation"
        rate, lo, hi, vol = (("cancel_rate", "cancel_ci_low", "cancel_ci_high", "orders") if is_cancel
                             else ("return_rate", "return_ci_low", "return_ci_high", "tracked_orders"))
        src = ctx.cur.assign(weekday=ctx.cur["weekday"].map(dict(enumerate(WEEKDAYS)))) if dim == "weekday" else ctx.cur
        seg = am.metrics_by(src, dim, ci=True)
        shown = seg[seg[vol] >= min_n].copy()
        hidden = len(seg) - len(shown)
        overall = ctx.k[rate]
        if not is_cancel:
            st.caption(":material/info: Return rates cover Merchant-fulfilled orders only. The report never "
                       "records a delivery or return for Amazon-fulfilled orders.")
        if dim == "state":
            shown = shown.sort_values(vol, ascending=False).head(20)
        if shown.empty:
            st.info("No segment reaches the minimum volume. Lower the threshold or widen the filters.",
                    icon=":material/tune:")
        else:
            shown["vs_overall"] = np.select(
                [shown[lo] > overall, shown[hi] < overall], ["Above overall", "Below overall"], "In line")
            c1, c2 = st.columns([1.35, 1], gap="medium")
            with c1, ui.card("oc-drivers"):
                ui.chart(ch.rate_bars(shown, dim, rate, lo, hi, f"{rate_kind} rate by {DIMS[dim].lower()}",
                                      reference=overall, volume=vol,
                                      volume_label="orders" if is_cancel else "tracked orders",
                                      height=max(300, 34 * len(shown) + 90)),
                         key="oc_driver_chart", filename=f"{rate}_by_{dim}")
            with c2, ui.card("oc-drivers-table"):
                above = shown[shown["vs_overall"] == "Above overall"].sort_values(rate, ascending=False)
                if len(above):
                    st.markdown(f"**Clearly above the overall {fmt_rate(overall)}:** "
                                + ", ".join(f"{r[dim]} ({fmt_rate(r[rate])})" for _, r in above.head(4).iterrows()))
                else:
                    st.markdown(f"**No segment is clearly above the overall {fmt_rate(overall)}** "
                                "(every interval overlaps it).")
                shown["ci"] = [f"{a * 100:.1f}–{b * 100:.1f}%" for a, b in zip(shown[lo], shown[hi], strict=True)]
                ui.table(shown.sort_values(rate, ascending=False)[[dim, vol, rate, "ci", "vs_overall"]],
                         column_config={dim: DIMS[dim], vol: st.column_config.NumberColumn(
                             "Orders" if is_cancel else "Tracked", format="%,d"),
                             rate: st.column_config.NumberColumn("Rate", format="percent"),
                             "ci": "95% CI", "vs_overall": "Versus overall"}, height=300)
                st.caption(f"{hidden} segment(s) below {min_n:,} {'orders' if is_cancel else 'tracked orders'} hidden. "
                           "'Above/below' means the whole 95% interval is on one side of the overall rate.")
                ui.download_csv(seg, f"{rate}_by_{dim}.csv", key="oc_seg_csv")

        # ---- trend -----------------------------------------------------------
        ui.section("Cancellation rate over time", "Trailing 7-day rate (cancelled ÷ orders), by fulfilment.")
        with ui.card("oc-trend"):
            rr = am.rolling_rate(ctx.cur, "cancelled_orders", "orders", by="fulfilment")
            if rr.empty:
                st.caption("Not enough days in the selection for a 7-day rolling rate.")
            else:
                rr["rate_pct"] = rr["rate"] * 100
                fig = ch.line(rr, "date", "rate_pct", None, "Cancellation rate (%)", hover_format=".1f",
                              color="fulfilment", markers=False, height=320,
                              color_map={"Amazon": th.SERIES_1, "Merchant": th.SERIES_2})
                fig.update_layout(hovermode="x unified")
                fig.update_yaxes(ticksuffix="%", rangemode="tozero")
                ui.chart(fig, key="oc_rolling", filename="cancellation_trend")
                st.caption("A ratio of 7-day sums (not an average of daily rates), so low-volume days "
                           "do not dominate.")

        with st.expander("Data quality for the current selection", icon=":material/rule:"):
            zero = ctx.cur[ctx.cur["qty"] == 0]
            st.markdown(
                f"- Zero-quantity lines: **{fmt_int(len(zero))}**, of which "
                f"**{fmt_rate(zero['is_cancelled'].mean() if len(zero) else np.nan)}** are cancelled: zero "
                "quantity is almost exclusively a cancellation marker (which is why `Qty` is excluded from the "
                "models as target leakage).\n"
                f"- Lines without Amount: **{fmt_int(ctx.cur['amount'].isna().sum())}** — excluded from sums, "
                "never imputed.\n"
                f"- Lines with Amount = 0: **{fmt_int((ctx.cur['amount'] == 0).sum())}** (kept as recorded).")
            miss = ctx.cur.isna().sum()
            miss = miss[miss > 0].rename_axis("column").reset_index(name="missing")
            miss["missing_pct"] = miss["missing"] / len(ctx.cur) * 100
            ui.table(miss, column_config={"missing_pct": st.column_config.NumberColumn("Missing %", format="%.2f%%")})

# ===========================================================================
# Statistical evidence (fixed results)
# ===========================================================================
with tab_stat:
    ui.fixed_results_badge()
    stat = ui.require_results("statistical", "Statistical results")
    if stat:
        t, m = stat
        c = m["chi2"]
        cont = t["chi2_contingency"].set_index("Fulfilment").rename(columns={"0": "Not cancelled", "1": "Cancelled"})
        exp_ = t["chi2_expected"].set_index("Fulfilment").rename(columns={"0": "Not cancelled", "1": "Cancelled"})
        rate_s = t["chi2_row_pct"].set_index("Fulfilment")["1"]
        ui.method_card(
            "Test 1 · Fulfilment method vs order cancellation",
            "Is the fulfilment method (Amazon vs Merchant) associated with whether an order is cancelled?",
            "Fulfilment method and cancellation are independent.",
            "Fulfilment method and cancellation are associated.",
            f"Chi-square test of independence on {fmt_int(c['n'])} resolved orders (one row per order; "
            "pending/shipping orders excluded), Yates-corrected 2×2 table; effect size Cramér's V.",
            [("χ²", fmt_num(c["chi2"])), ("df", str(c["dof"])), ("p-value", fmt_p(c["p_value"])),
             ("Cramér's V", f"{c['cramers_v']:.4f}")],
            "Reject H₀." if c["reject_h0"] else "Fail to reject H₀.",
            f"Merchant-fulfilled orders are cancelled more often ({rate_s['Merchant']:.2f}%) than "
            f"Amazon-fulfilled orders ({rate_s['Amazon']:.2f}%), a gap of "
            f"{rate_s['Merchant'] - rate_s['Amazon']:.2f} points. The association is statistically "
            f"significant but **{effect_label(c['cramers_v'], 'cramers_v')}** in size: fulfilment explains "
            "very little of why orders are cancelled.",
            ["Association, not causation.",
             f"All expected counts ≥ 5 (minimum {fmt_num(c['min_expected'])}), so the test's assumption holds."],
        )
        c1, c2 = st.columns(2)
        with c1, ui.card("st-observed"):
            ui.card_title("Observed orders")
            ui.table(cont, hide_index=False)
            ui.card_title("Expected under H₀")
            ui.table(exp_.round(1), hide_index=False)
        with c2, ui.card("st-rates"):
            r = rate_s.reset_index().rename(columns={"1": "Cancellation rate"})
            ui.chart(ch.bar(r, "Fulfilment", "Cancellation rate", "Order cancellation rate", value_format=".2f",
                            y_title="%", height=300, text_suffix="%"), key="st_chi_bar", filename="chi2_rates")

        k = m["kw_amount"]
        # Display labels only: the report spells one category in lower case ('kurta').
        kw_summary = t["kw_amount_summary"].assign(Category=lambda x: x["Category"].str.title())
        by_median = kw_summary.sort_values("median", ascending=False)
        hi_txt = ", ".join(f"*{cn}* (₹{v:,.0f})" for cn, v in by_median.head(3)[["Category", "median"]].values)
        lo_txt = ", ".join(f"*{cn}* (₹{v:,.0f})" for cn, v in by_median.tail(2)[["Category", "median"]].values)
        ui.method_card(
            "Test 2 · Order amount across product categories",
            "Do order amounts differ between product categories?",
            "Order-amount distributions are equal across categories.",
            "At least one category's distribution differs.",
            f"Kruskal-Wallis H test on {fmt_int(k['n'])} single-category orders with a complete Amount "
            f"(one aggregated value per order, {k['k']} categories; *Dupatta* excluded for too few orders). "
            "Post-hoc Dunn tests with Holm correction; effect size ε².",
            [("H", fmt_num(k["H"])), ("p-value", fmt_p(k["p_value"])), ("ε²", f"{k['epsilon_squared']:.4f}"),
             ("Pairs that differ", f"{k['dunn_significant_pairs']} / {k['dunn_total_pairs']}")],
            "Reject H₀." if k["reject_h0"] else "Fail to reject H₀.",
            f"Order amounts differ markedly by category; the effect is "
            f"**{effect_label(k['epsilon_squared'], 'epsilon_squared')}** (ε² = {k['epsilon_squared']:.2f}). "
            f"Highest median order amounts: {hi_txt}; lowest: {lo_txt}.",
            ["Assumes row-level Amount values can be summed into an order amount.",
             "The notebook's written summary reports 24/28 significant pairs and lists Top–Western Dress as "
             "non-significant; its printed Dunn table (reproduced here) shows 25/28, with Top–Western Dress "
             "significant."],
        )
        sample = t["kw_amount_sample"].assign(Category=lambda x: x["Category"].str.title())
        order = by_median["Category"].tolist()
        c1, c2 = st.columns([1.2, 1])
        with c1, ui.card("st-kw"):
            ui.chart(ch.box(sample, "Category", "order_amount", "Order amount by category",
                            y_title="Order amount (₹)", order=order, height=420), key="st_kw_box",
                     filename="order_amount_by_category")
        with c2, ui.card("st-dunn"):
            dunn = t["kw_amount_dunn"].set_index("index") if "index" in t["kw_amount_dunn"] else t["kw_amount_dunn"]
            dunn = dunn.rename(index=str.title, columns=str.title)
            ui.chart(ch.heatmap(dunn, "Dunn test, Holm-adjusted p-values", fmt=".3f",
                                colorscale=[[0, th.SEQUENTIAL[-1]], [0.5, th.SEQUENTIAL[4]], [1, "#F2F4F7"]],
                                zmin=0, zmax=0.1, height=420, colorbar_title="p (adj.)"),
                     key="st_dunn", filename="dunn_matrix")
            st.caption("Light cells (p ≥ 0.05) mark the pairs that do not differ.")
        ui.table(kw_summary, column_config={
            "count": st.column_config.NumberColumn("Orders", format="%,d"),
            "mean": st.column_config.NumberColumn("Mean", format="₹%.0f"),
            "median": st.column_config.NumberColumn("Median", format="₹%.0f"),
            "std": st.column_config.NumberColumn("Std. dev.", format="₹%.0f")})

        with st.expander("Supporting analysis · feature screening for the cancellation model (April orders)"):
            fs = t["feature_screening"].copy()
            st.markdown(
                "Before modelling (Experiment 1.1), each candidate feature was tested against cancellation on "
                "April training orders: Mann-Whitney U for numeric features, chi-square for categorical ones, "
                f"with Benjamini-Hochberg correction. **{int(fs['Significant'].sum())} of {len(fs)}** features "
                f"are significant, but every effect size is tiny (largest {fs['Effect_Size'].abs().max():.3f}): "
                "a first sign that cancellations are hard to predict. `Qty` was excluded because a zero "
                "quantity is recorded *after* cancellation (target leakage).")
            ui.table(fs[["Feature", "Test", "P_Value", "Adjusted_P_Value", "Effect_Size", "Effect_Type", "Significant"]],
                     column_config={"P_Value": st.column_config.NumberColumn("p", format="%.2e"),
                                    "Adjusted_P_Value": st.column_config.NumberColumn("p (BH)", format="%.2e"),
                                    "Effect_Size": st.column_config.NumberColumn("Effect size", format="%.4f")},
                     height=320)
            s = m["ship_state"]
            st.caption(f"Ship state after merging spelling variants and grouping states with < 100 April orders "
                       f"into 'Other': χ² = {s['chi2']:.2f}, df = {s['dof']}, Cramér's V = {s['cramers_v']:.4f}.")

# ===========================================================================
# Cancellation risk models (fixed results)
# ===========================================================================
EXPERIMENTS = {
    "Experiment 1 · evaluated on June (test)": "cancellation_exp1",
    "Experiment 1.1 · evaluated on May (validation)": "cancellation_exp11",
}


def _binary_metrics(y: np.ndarray, yhat: np.ndarray) -> dict[str, float]:
    """Precision, recall, F1 and accuracy without scikit-learn."""
    tp = int(((y == 1) & (yhat == 1)).sum())
    fp = int(((y == 0) & (yhat == 1)).sum())
    fn = int(((y == 1) & (yhat == 0)).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "accuracy": float((y == yhat).mean())}


with tab_pred:
    ui.fixed_results_badge()
    st.markdown(
        "**Goal.** Estimate, from information known when an order is placed (fulfilment, channel, service "
        "level, B2B flag, destination state, product categories and sizes, date), whether the order will be "
        "**cancelled**. Orders still pending, waiting for pick-up or marked 'Shipping' are excluded because they "
        "can still be cancelled.\n\n"
        "The two experiments are **related attempts at the same problem**: Experiment 1.1 refines the "
        "features, trains on April and validates on May, and rebalances the classes (undersampling to 65:35 "
        "or SMOTENC to 70:30).")
    choice = st.radio("Experiment", list(EXPERIMENTS), horizontal=True, key="amz_exp")
    bundle = EXPERIMENTS[choice]
    res = ui.require_results(bundle, "Model results")
    if res:
        t, m = res
        ref = (app_cache.reference() or {}).get(bundle, {})
        met = metrics_vs_notebook(t["metrics"], ref.get("metrics"))
        baseline = m["positive_rate"]
        ui.note(f"Both experiments find only a **weak signal**: ROC-AUC {met['ROC-AUC'].min():.2f}–"
                f"{met['ROC-AUC'].max():.2f}, and PR-AUC barely above the share of cancelled orders "
                f"({baseline:.3f}). Unweighted models predict almost no cancellations, so their accuracy "
                f"(~{met['Accuracy'].max():.0%}) is misleading. These models are not production-ready.",
                "limitation")

        ui.card_title("Data splits")
        split = t["split_summary"].copy()
        split["start"] = split["start"].map(fmt_date)
        split["end"] = split["end"].map(fmt_date)
        ui.table(split, column_config={
            "split": "Split", "orders": st.column_config.NumberColumn("Orders", format="%,d"),
            "cancelled": st.column_config.NumberColumn("Cancelled", format="%,d"),
            "cancel_rate_pct": st.column_config.NumberColumn("Cancellation rate", format="%.2f%%"),
            "start": "From", "end": "To"})

        ui.section(f"Model comparison · {m['eval_split']}")
        has_ref = bool(ref)
        drift = met[~met["matches_notebook"]] if has_ref else met.iloc[0:0]
        if has_ref and len(drift):
            st.caption(f":material/sync_problem: {len(drift)} model(s) differ slightly from the notebook's "
                       "printed metrics because of platform/library randomness (XGBoost threading, CatBoost, "
                       "SMOTE neighbour ties). Values shown are from the re-built models, so they agree with the "
                       "confusion matrices below.")
        show_nb = st.toggle("Show the notebook's printed metrics alongside", value=False,
                            key=f"nb_{bundle}", disabled=not has_ref)
        cols = ["Model"] + METRIC_COLS
        if show_nb and has_ref:
            cols += [f"Notebook {c_}" for c_ in METRIC_COLS] + ["max_abs_diff", "matches_notebook"]
        cfg = {c_: st.column_config.NumberColumn(c_, format="%.4f") for c_ in METRIC_COLS}
        cfg.update({f"Notebook {c_}": st.column_config.NumberColumn(f"NB {c_}", format="%.4f") for c_ in METRIC_COLS})
        cfg["max_abs_diff"] = st.column_config.NumberColumn("Max |Δ|", format="%.4f")
        cfg["matches_notebook"] = st.column_config.CheckboxColumn("Matches notebook")
        ui.table(met.sort_values("PR-AUC", ascending=False)[cols], column_config=cfg)
        heat = met.set_index("Model")[["Precision", "Recall", "F1-Score", "ROC-AUC", "PR-AUC"]]
        heat = heat.loc[heat["PR-AUC"].sort_values(ascending=False).index]
        ui.chart(ch.heatmap(heat, "Metrics by model (sorted by PR-AUC)", fmt=".3f", zmin=0, zmax=1,
                            height=max(300, 34 * len(heat) + 80), colorbar_title="score"),
                 key=f"pred_heat_{bundle}", filename=f"{bundle}_metrics")
        st.caption(f"PR-AUC is the most informative metric because only ~{baseline:.0%} of orders are "
                   f"cancelled: a model with no skill scores {baseline:.3f}; random ranking scores ROC-AUC 0.5.")

        ui.section("Inspect a model")
        options = met.sort_values("PR-AUC", ascending=False)["Model"].tolist()
        default = options.index(met.loc[met["F1-Score"].idxmax(), "Model"])
        model_name = st.selectbox("Model (ordered by PR-AUC; opens on the best F1)", options, index=default,
                                  key=f"model_{bundle}")
        preds = t["predictions"]
        prob_col, pred_col = f"prob__{model_name}", f"pred__{model_name}"
        c1, c2 = st.columns([1, 1.3])
        with c1, ui.card("pred-confusion"):
            ui.chart(ch.confusion_matrix(m["confusion_matrices"][model_name], f"Confusion matrix · {model_name}"),
                     key=f"cm_{bundle}", filename=f"confusion_{model_name}")
            nb_cm = ref.get("confusion_matrices", {}).get(model_name)
            if nb_cm and nb_cm != m["confusion_matrices"][model_name]:
                st.caption(f"Notebook's printed matrix: {nb_cm}")
        with c2, ui.card("pred-report"):
            rep = pd.DataFrame(m["reports"][model_name]).T.drop(index="accuracy", errors="ignore")
            ui.table(rep.rename_axis("Class").reset_index(), column_config={
                "precision": st.column_config.NumberColumn("Precision", format="%.3f"),
                "recall": st.column_config.NumberColumn("Recall", format="%.3f"),
                "f1-score": st.column_config.NumberColumn("F1", format="%.3f"),
                "support": st.column_config.NumberColumn("Support", format="%,d")})
            row = met.set_index("Model").loc[model_name]
            flagged = int(preds[pred_col].sum())
            if flagged == 0:
                st.markdown(f"This model **never predicts a cancellation**: it labels all {fmt_int(len(preds))} "
                            f"orders as not cancelled. Its accuracy ({row['Accuracy']:.1%}) only reflects the class "
                            f"imbalance; ranking ability ROC-AUC {row['ROC-AUC']:.3f}, PR-AUC {row['PR-AUC']:.3f}.")
            else:
                st.markdown(f"The model flags **{fmt_int(flagged)}** orders. Of the "
                            f"**{fmt_int(preds['cancelled'].sum())}** cancelled orders it catches "
                            f"**{fmt_pct(row['Recall'] * 100, 1)}** (recall); of the orders it flags, "
                            f"**{fmt_pct(row['Precision'] * 100, 1)}** are actually cancelled (precision), "
                            f"against a base rate of {fmt_pct(baseline * 100, 1)}.")

        with st.expander("Explore the decision threshold (exploratory, not part of the notebook)",
                         icon=":material/tune:"):
            st.warning("The threshold is explored **on the evaluation month itself**, so any threshold chosen "
                       "here is optimistically biased. A real deployment would tune it on validation data "
                       "and report performance on an untouched test period.", icon=":material/warning:")
            thr = st.slider("Threshold", 0.05, 0.95, 0.5, 0.01, key=f"thr_{bundle}")
            y = preds["cancelled"].to_numpy().astype(int)
            yhat = (preds[prob_col].to_numpy() >= thr).astype(int)
            bm = _binary_metrics(y, yhat)
            ui.kpi_cards([
                {"label": "Flagged orders", "value": fmt_int(yhat.sum())},
                {"label": "Precision", "value": f"{bm['precision']:.3f}"},
                {"label": "Recall", "value": f"{bm['recall']:.3f}"},
                {"label": "F1", "value": f"{bm['f1']:.3f}"},
                {"label": "Accuracy", "value": f"{bm['accuracy']:.3f}"},
            ], columns=5)
            ui.chart(ch.probability_distribution(preds, prob_col, "cancelled", thr,
                                                 "Predicted probability by actual outcome"),
                     key=f"probdist_{bundle}", filename="probability_distribution")

        ui.section("Prediction outputs")
        outcome = np.select(
            [(preds["cancelled"] == 1) & (preds[pred_col] == 1), (preds["cancelled"] == 0) & (preds[pred_col] == 1),
             (preds["cancelled"] == 1) & (preds[pred_col] == 0)],
            ["True positive", "False positive", "False negative"], "True negative")
        view = preds.assign(Outcome=outcome, Probability=preds[prob_col])
        pick = st.multiselect("Outcome", ["True positive", "False positive", "False negative", "True negative"],
                              default=["True positive", "False positive"], key=f"outcome_{bundle}",
                              placeholder="All outcomes")
        if pick:
            view = view[view["Outcome"].isin(pick)]
        feature_cols = [c_ for c_ in view.columns if not c_.startswith(("prob__", "pred__"))
                        and c_ not in ("Outcome", "Probability", "cancelled")]
        view = view.sort_values("Probability", ascending=False)
        st.caption(f"{fmt_int(len(view))} orders · highest predicted risk first (first 500 shown).")
        ui.table(view[feature_cols + ["cancelled", "Probability", "Outcome"]].head(500),
                 column_config={"Probability": st.column_config.ProgressColumn(
                     "Predicted risk", format="%.3f", min_value=0.0, max_value=1.0),
                     "cancelled": st.column_config.CheckboxColumn("Actually cancelled"),
                     "Date": st.column_config.DateColumn("Date")}, height=380)
        ui.download_csv(view[feature_cols + ["cancelled", "Probability", "Outcome"]],
                        f"{bundle}_{model_name.replace(' ', '_').lower()}_predictions.csv",
                        label="Download predictions (CSV)", key=f"pred_csv_{bundle}")

        with st.expander("How to read these results"):
            st.markdown(
                "- **Accuracy is not a useful metric here.** Predicting 'not cancelled' for every order already "
                f"scores ~{1 - baseline:.0%}.\n"
                "- **Class weighting and resampling** trade precision for recall: balanced models flag far "
                "more orders, but most flagged orders are not cancelled.\n"
                "- **Experiment 1.1** was only evaluated on the May validation month in the notebook; its June "
                "test month was never scored, so the two experiments are not evaluated on the same period.\n"
                "- **Business use.** At this level of signal the models could at most support exploratory "
                "prioritisation; they confirm the statistical finding that order attributes explain little of "
                "cancellation behaviour.")
