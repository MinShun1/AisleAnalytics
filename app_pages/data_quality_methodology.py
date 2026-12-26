"""Data quality & methodology — dataset health, live data-quality checks,
reproduction against the notebook, KPI definitions, data dictionary and the
methodological decisions behind every page."""
import pandas as pd
import streamlit as st

from src.analysis import amazon as am
from src.analysis import descriptive as d
from src.config import DISPLAY_STATE_MAPPING, OUTCOME_BY_STATUS
from src.data import app_cache
from src.data.app_cache import DATASETS
from src.data.dictionary import COLUMN_DESCRIPTIONS, DATASET_INFO, KPI_GLOSSARY, METHODOLOGY_NOTES
from src.utils.formatting import fmt_int, fmt_rate
from src.visualization import charts as ch
from src.visualization import components as ui
from src.visualization import departments as dept

ui.require_data()
ui.page_header(dept.QUALITY,
               "How trustworthy are the numbers? Dataset health, automated checks, reproduction against the "
               "source notebook, KPI definitions and every analytical decision, in one place.")

tab_health, tab_checks, tab_repro, tab_kpi, tab_dict, tab_method = st.tabs([
    ":material/monitor_heart: Dataset health", ":material/fact_check: Data-quality checks",
    ":material/sync_alt: Reproduction", ":material/functions: KPI definitions",
    ":material/menu_book: Data dictionary", ":material/description: Methodology"])


def _area_label(area: pd.Series) -> pd.Series:
    names = {"exp1": "cancellation exp. 1", "exp1.1": "cancellation exp. 1.1", "stats": "hypothesis tests",
             "pnl_2021": "P&L 2021"}
    return area.replace(names).str.replace("_", " ").map(lambda a: a[0].upper() + a[1:])


def _short(value) -> str:
    """Numbers at six significant digits; anything else unchanged."""
    try:
        return f"{float(value):.6g}"
    except (TypeError, ValueError):
        return str(value)


def _coverage(df: pd.DataFrame) -> str:
    for col in ("Date", "date"):
        if col in df.columns and pd.api.types.is_datetime64_any_dtype(df[col]):
            return f"{df[col].min():%d %b %Y} – {df[col].max():%d %b %Y}"
    return "—"


# ===========================================================================
with tab_health:
    rows = []
    for name in DATASETS:
        df = app_cache.dataset(name)
        cells = df.size
        rows.append({"dataset": name, "rows": len(df), "columns": df.shape[1], "coverage": _coverage(df),
                     "missing_cells_pct": df.isna().sum().sum() / cells * 100 if cells else 0,
                     "duplicate_rows": int(df.duplicated().sum()),
                     "source file": DATASET_INFO[name][0], "description": DATASET_INFO[name][1]})
    health = pd.DataFrame(rows)
    analysis = health[health["dataset"] != "international_full"]   # pre-dedup copy kept for audit only
    ui.kpi_cards([
        {"label": "Datasets", "value": str(len(health))},
        {"label": "Rows analysed", "value": fmt_int(analysis["rows"].sum()),
         "help": "Excludes international_full, the pre-de-duplication copy kept for the audit trail."},
        {"label": "Duplicate rows", "value": fmt_int(analysis["duplicate_rows"].sum()),
         "help": "Exact duplicate rows in the analysis datasets after cleaning. international_full (the "
                 "pre-de-duplication copy) is excluded on purpose."},
        {"label": "Amazon days covered", "value": fmt_int(app_cache.dataset("amazon")["Date"].nunique()),
         "help": _coverage(app_cache.dataset("amazon"))},
    ], columns=4)
    ui.table(health, column_config={
        "dataset": "Dataset", "source file": "Source file", "description": "Description",
        "rows": st.column_config.NumberColumn("Rows", format="%,d"), "columns": "Columns", "coverage": "Coverage",
        "missing_cells_pct": st.column_config.ProgressColumn("Missing cells", format="%.1f%%", min_value=0,
                                                             max_value=100),
        "duplicate_rows": "Exact duplicates"})
    ui.section("Missing values by column")
    pick = st.selectbox("Dataset", DATASETS, key="dq_dataset")
    df = app_cache.dataset(pick)
    miss = d.missing_summary(df).reset_index(names="column")
    if miss.empty:
        st.success(f"No missing values in **{pick}**.", icon=":material/check_circle:")
    else:
        c1, c2 = st.columns([1.3, 1], gap="medium")
        with c1, ui.card("dq-missing"):
            ui.chart(ch.bar(miss, "column", "missing_pct", f"Missing values in {pick} (% of rows)", horizontal=True,
                            value_format=".1f", text_suffix="%", x_title="% of rows",
                            height=max(240, 30 * len(miss) + 80)), key="dq_missing_chart", filename=f"missing_{pick}")
        with c2, ui.card("dq-missing-table"):
            ui.table(miss, column_config={"column": "Column",
                                          "missing_count": st.column_config.NumberColumn("Missing", format="%,d"),
                                          "missing_pct": st.column_config.NumberColumn("Missing %", format="%.2f%%")})
            st.caption("Missing values are shown and labelled throughout the dashboard; none are imputed.")

# ===========================================================================
with tab_checks:
    st.caption("Evaluated live on the shipped data every time the page loads.")
    raw = app_cache.dataset("amazon")
    view = app_cache.amazon()
    intl_full, intl = app_cache.dataset("international_full"), app_cache.dataset("international")
    product = app_cache.dataset("product")
    per_order = raw.groupby("Order ID").agg(statuses=("Status", "nunique"), fulfil=("Fulfilment", "nunique"),
                                            dates=("Date", "nunique"))
    multi = int(((per_order["statuses"] > 1) | (per_order["fulfil"] > 1) | (per_order["dates"] > 1)).sum())
    zero = raw[raw["Qty"] == 0]
    raw_states = raw["ship-state"].dropna().astype(str).str.strip().str.upper()
    variants = sorted(set(raw_states) & set(DISPLAY_STATE_MAPPING))
    unmapped_status = sorted(set(raw["Status"].dropna()) - set(OUTCOME_BY_STATUS))
    dup_lines = int(raw.duplicated(subset=["Order ID", "sku"]).sum())
    all_k = am.kpis(view)
    untracked = int(view.loc[view["outcome"] == "Shipped, untracked", "order_code"].nunique())
    partial = app_cache.amazon_partial_days()
    per_day = view.groupby("date")["order_code"].nunique()
    list_amount = intl["pcs"] * intl["rate"]
    exact_gross = ((list_amount - intl["gross_amt"]).abs() <= 0.01 * intl["gross_amt"]).mean()
    max_gap = (1 - intl["gross_amt"] / list_amount).max()
    sums_match = abs(view["amount"].sum() - raw["Amount"].sum()) < 0.01 and len(view) == len(raw)
    checks = [
        ("Each order has one status, fulfilment type and date", multi == 0,
         f"{fmt_int(multi)} orders violate this" if multi else "Holds for all orders → order-level KPIs are unambiguous"),
        ("Every status maps to a business outcome", not unmapped_status,
         "All statuses mapped" if not unmapped_status else f"Unmapped: {', '.join(unmapped_status)}"),
        ("Dashboard view preserves rows and amounts", sums_match,
         f"{fmt_int(len(view))} lines, ₹{view['amount'].sum():,.0f} in both the reproduction frame and the view"),
        ("Zero quantity marks cancellation", zero["Status"].eq("Cancelled").mean() > 0.9,
         f"{fmt_rate(zero['Status'].eq('Cancelled').mean())} of {fmt_int(len(zero))} zero-quantity lines are cancelled"),
        ("Amount missing only where expected", raw.loc[raw["Amount"].isna(), "Status"].eq("Cancelled").mean() > 0.9,
         f"{fmt_int(raw['Amount'].isna().sum())} lines without Amount; "
         f"{fmt_rate(raw.loc[raw['Amount'].isna(), 'Status'].eq('Cancelled').mean())} are cancelled"),
        ("State spelling variants normalised", True,
         f"{len(variants)} raw variants merged ({', '.join(variants)}); "
         f"{raw_states.nunique()} raw values → {view.loc[view['state'] != 'Unknown', 'state'].nunique()} display names"),
        ("Order ID + SKU repeated lines", dup_lines < 50,
         f"{fmt_int(dup_lines)} repeated order/SKU lines kept as recorded (no line ID to resolve them)"),
        ("International de-duplication", True,
         f"{fmt_int(len(intl_full) - len(intl))} of {fmt_int(len(intl_full))} rows removed "
         f"({fmt_rate((len(intl_full) - len(intl)) / len(intl_full))}) under the candidate-key assumption"),
        ("No exact duplicates left in the International analysis table", not intl.duplicated().any(),
         f"{fmt_int(intl.duplicated().sum())} exact duplicate rows remain, "
         f"{fmt_rate(intl.loc[intl.duplicated(keep=False), 'sku'].isna().mean() if intl.duplicated().any() else 0)} "
         "of them without an SKU: rows with an incomplete key are kept by design (identity cannot be established), "
         "so they may still double-count"),
        ("Inventory SKUs unique", d.duplicated_skus(product)["sku_standardized"].nunique() == 0,
         f"{d.duplicated_skus(product)['sku_standardized'].nunique()} SKUs appear twice with different attributes "
         "(kept, flagged; stock summed in the stock-vs-demand view)"),
        ("Promotion ids recorded evenly", False,
         f"Promotion ids on {fmt_rate(view.loc[view['is_cancelled'], 'has_promotion'].mean())} of cancelled lines, "
         f"{fmt_rate(view.loc[view['is_tracked'], 'has_promotion'].mean())} of shipped Merchant lines and "
         f"{fmt_rate(view.loc[view['outcome'] == 'Shipped, untracked', 'has_promotion'].mean())} of shipped Amazon "
         "lines → promotions are not compared on cancellation, and AOV only within Amazon fulfilment"),
        ("Returns recorded for every fulfilment type", not untracked,
         f"{fmt_int(untracked)} shipped orders ({fmt_rate(untracked / all_k['orders'])} of all orders) are "
         "Amazon-fulfilled and stop at 'Shipped' → excluded from the return rate; "
         f"{fmt_int(all_k['tracked_orders'])} tracked orders remain"),
        ("First and last day complete", not partial, (
            "; ".join(f"{day:%d %b %Y}: {fmt_int(per_day[day])} orders vs a median day of "
                      f"{fmt_int(per_day.median())}" for day in sorted(partial))
            + " → left out of daily averages and comparisons") if partial else "Both edges look complete"),
        ("Wholesale amount equals pieces × rate", exact_gross > 0.99,
         f"Holds within 1% for {fmt_rate(exact_gross)} of records; the rest are lower than pieces × rate by up to "
         f"{fmt_rate(max_gap)}. The source does not say why (a discount is plausible), so the recorded gross amount "
         "is used as is"),
    ]
    ui.checklist(checks)
    with st.expander("Status → outcome mapping", icon=":material/account_tree:"):
        st.dataframe(pd.DataFrame(sorted(OUTCOME_BY_STATUS.items(), key=lambda kv: kv[1]),
                                  columns=["Status in report", "Outcome"]), hide_index=True, width="stretch")
    with st.expander("State normalisation mapping", icon=":material/map:"):
        st.dataframe(pd.DataFrame(sorted(DISPLAY_STATE_MAPPING.items()), columns=["Raw value", "Display state"]),
                     hide_index=True, width="stretch")

# ===========================================================================
with tab_repro:
    st.markdown("The offline build (`scripts/build_artifacts.py`) re-runs the notebook's preprocessing, every "
                "hypothesis test and every model with the notebook's configurations, splits and seeds, then "
                "compares each reproduced value with the value the notebook printed "
                "(`tests/reference_values.json`). Differences are reported, never hidden.")
    res = ui.require_results("reconciliation", "Reconciliation results")
    if res:
        t, m = res
        rep = t["report"]
        ok = int((rep["status"] == "OK").sum())
        ui.kpi_cards([
            {"label": "Values checked", "value": fmt_int(len(rep))},
            {"label": "Reproduced exactly", "value": f"{ok} / {len(rep)}",
             "help": "Equal to the notebook within its printed precision."},
            {"label": "Areas with drift", "value": str(rep.loc[rep["status"] != "OK", "area"].nunique())},
            {"label": "Build time", "value": f"{m.get('built_seconds', 0):.0f} s"},
        ], columns=4)
        summ = rep.groupby("area")["status"].value_counts().unstack(fill_value=0).reset_index()
        for col in ("OK", "DIFF"):
            if col not in summ:
                summ[col] = 0
        long = summ.melt(id_vars="area", value_vars=["OK", "DIFF"], var_name="Status", value_name="Checks")
        long["Status"] = long["Status"].map({"OK": "Reproduced exactly", "DIFF": "Differs"})
        long["area"] = _area_label(long["area"])
        with ui.card("repro-chart"):
            fig = ch.bar(long, "area", "Checks", "Checks by area", color="Status", value_format=",d", height=440,
                         horizontal=True, barmode="relative", text=False,
                         color_map={"Reproduced exactly": ch.PALETTE[0], "Differs": ch.PALETTE[1]})
            ui.chart(fig, key="repro_chart", filename="reconciliation")
        st.markdown("**Where values differ, and why.** Differences are confined to models with platform-dependent "
                    "randomness (XGBoost multithreaded sums, CatBoost, SMOTE neighbour ties) and to SES/Holt, whose "
                    "parameters come from a numerical optimiser. None changes a conclusion.")
        only_diff = st.toggle("Show differences only", value=True, key="repro_diff")
        show = rep[rep["status"] != "OK"] if only_diff else rep
        show = show.assign(area=_area_label(show["area"]), notebook=show["notebook"].map(_short),
                           reproduced=show["reproduced"].map(_short),
                           status=show["status"].map({"OK": "Reproduced", "DIFF": "Differs"}))
        ui.table(show, column_config={"area": "Area", "check": "Check", "notebook": "Notebook",
                                      "reproduced": "Reproduced", "tolerance": "Tolerance", "status": "Status"},
                 height=360)
        ui.download_csv(rep.astype(str), "reconciliation_report.csv", key="repro_csv")

# ===========================================================================
with tab_kpi:
    st.table(pd.DataFrame(KPI_GLOSSARY, columns=["KPI", "Definition", "Notes"]).set_index("KPI"))   # wraps long text
    st.caption("Business outcomes group the report's 13 statuses; see *Data-quality checks* for the mapping.")

# ===========================================================================
with tab_dict:
    st.caption("The Kaggle page has one-line descriptions for some columns. The descriptions here extend them with what "
               "the values show; statistics are computed live from the processed files.")
    for name in DATASETS:
        df = app_cache.dataset(name)
        with st.expander(f"{name} · {DATASET_INFO[name][1]}", icon=":material/table_chart:"):
            desc = COLUMN_DESCRIPTIONS.get(name if name != "international_full" else "international", {})
            rows = []
            for col in df.columns:
                s = df[col]
                example = s.dropna().iloc[0] if s.notna().any() else None
                rows.append({"column": col, "type": str(s.dtype), "non_null": int(s.notna().sum()),
                             "missing_pct": s.isna().mean() * 100, "unique": int(s.nunique()),
                             "example": str(example)[:40] if example is not None else "—",
                             "description": desc.get(col, "")})
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
                "column": "Column", "type": "Type", "unique": "Unique", "example": "Example",
                "description": st.column_config.TextColumn("Description", width="large"),
                "missing_pct": st.column_config.NumberColumn("Missing %", format="%.1f%%"),
                "non_null": st.column_config.NumberColumn("Non-null", format="%,d")})

# ===========================================================================
with tab_method:
    for title, text in METHODOLOGY_NOTES:
        st.markdown(f"**{title}.** {text}")
    st.markdown("**Limitations.**")
    st.markdown(
        "- *Gross* order value is not revenue: it includes cancelled and returned lines. *Net* order value "
        "excludes them but is not accounting revenue or profit: the report has no fees, taxes or costs.\n"
        "- Deliveries and returns are only recorded for Merchant-fulfilled orders. The return rate covers those "
        "orders only, and net order value is an upper bound.\n"
        "- Orders placed near the end of the report had little time to be returned, so return rates for the most "
        "recent weeks are understated.\n"
        "- The first and last day of the Amazon report are truncated. They count towards totals but are left out of "
        "daily averages and period comparisons.\n"
        "- Cancellation models have very weak predictive power and are not production-ready.\n"
        "- International results depend on the de-duplication assumption; April–May 2022 records have no SKU, and "
        "May 2022 is a partial month.\n"
        "- Forecasting uses 11 monthly observations and one annual cycle; exploratory only.\n"
        "- Stock is a single snapshot without a date or history.\n"
        "- Statistical tests on transaction-level international data treat repeated purchases as independent; "
        "their p-values are optimistic.")
