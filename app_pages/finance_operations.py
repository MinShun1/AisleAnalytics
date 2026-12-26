"""Finance & operations — receipts, expense reconciliation, warehouse
tariffs and the P&L 2021 pricing reference. Descriptive only: these files
are very small (as in the notebook, no tests or models are applied)."""
import streamlit as st

from src.analysis import descriptive as d
from src.config import MARKETPLACE_COLS
from src.data import app_cache
from src.utils.formatting import fmt_int, fmt_num, fmt_pct
from src.visualization import charts as ch
from src.visualization import components as ui
from src.visualization import departments as dept


def price_label(column: str) -> str:
    """'amazon_fba_mrp' -> 'Amazon FBA MRP'."""
    return " ".join(w.upper() if w in {"mrp", "fba", "tp"} else w.title() for w in column.split("_"))


ui.require_data()
received = app_cache.dataset("received_amount")
expense = app_cache.dataset("expense_detail")
warehouse = app_cache.dataset("warehouse_pricing")
pnl = app_cache.dataset("pnl_2021")
may = app_cache.dataset("may_2022")

ui.page_header(dept.BACK_OFFICE,
               "Supporting records: money received, event expenses, warehouse service tariffs and the "
               "P&L 2021 pricing reference.")
ui.note(f"These datasets are very small ({len(received)} receipts, {len(expense)} expense lines, "
        f"{len(warehouse)} tariff rows). They support description only; no statistical test or model is "
        "applied, as in the notebook.", "limitation")

tab_cash, tab_wh, tab_pnl = st.tabs([":material/payments: Receipts & expenses",
                                     ":material/warehouse: Warehouse pricing",
                                     ":material/receipt_long: P&L 2021 reference"])

with tab_cash:
    rec = d.expense_reconciliation(expense)
    total_received = received["received_amount"].sum()
    ui.kpi_cards([
        {"label": "Total received", "value": fmt_int(total_received),
         "help": f"{len(received)} receipts, {received['date'].min():%d %b} – {received['date'].max():%d %b %Y}."},
        {"label": "Gross expense", "value": fmt_int(rec["gross_expense"]),
         "help": "Sum of positive expense items (summary row excluded)."},
        {"label": "Pending amount", "value": fmt_int(rec["pending_amount"]),
         "help": "Negative 'Pending Amount' line, treated as a deduction."},
        {"label": "Net expense", "value": fmt_int(rec["net_expense"]), "help": "Gross expense + pending amount."},
        {"label": "Recorded summary", "value": fmt_int(rec["recorded_summary"]),
         "help": "Final row of the expense file (no description)."},
    ], columns=5, lead=True)
    match = rec["net_expense"] == rec["recorded_summary"]
    vs_received = ("equals" if rec["net_expense"] == total_received else
                   f"differs from ({fmt_int(rec['net_expense'] - total_received)})")
    ui.note(f"Reconciliation {'holds' if match else 'does NOT hold'}: {fmt_int(rec['gross_expense'])} − "
            f"{fmt_int(abs(rec['pending_amount']))} = {fmt_int(rec['net_expense'])} vs recorded summary "
            f"{fmt_int(rec['recorded_summary'])}. Net expense {vs_received} total received "
            f"({fmt_int(total_received)}).", "success" if match else "warning")
    c1, c2 = st.columns(2, gap="medium")
    with c1, ui.card("fin-received"):
        r = received.assign(Date=received["date"].dt.strftime("%d %b %Y"))
        ui.chart(ch.bar(r, "Date", "received_amount", "Amount received by date", y_title="Amount", height=320),
                 key="fin_received", filename="received")
        st.caption(f"{len(received)} data points are too few for trends.")
    with c2, ui.card("fin-waterfall"):
        ui.chart(ch.waterfall(["Gross expense", "Pending amount", "Net expense"],
                              [rec["gross_expense"], rec["pending_amount"], 0],
                              ["relative", "relative", "total"], "Expense reconciliation", height=320),
                 key="fin_waterfall", filename="expense_reconciliation")
    with ui.card("fin-items"):
        items = d.expense_items(expense)
        ui.chart(ch.bar(items, "expense_item", "expense_amount", "Expense items (positive amounts)",
                        horizontal=True, x_title="Amount", height=420), key="fin_items", filename="expense_items")
    with st.expander("Raw expense records and interpretation", icon=":material/table:"):
        ui.table(expense.rename(columns={"expense_item": "Item", "expense_amount": "Amount"}))
        ui.download_csv(expense, "expense_detail.csv", key="fin_csv")
        st.markdown(
            "- The subtotal line in the raw file was removed during cleaning to avoid double counting.\n"
            "- The final unlabelled line is the file's summary (net) amount, per the notebook's reconciliation "
            "(section 6.5.3). An earlier KPI table summed it with the items; that figure is not used here.\n"
            "- Spellings such as *Choclate* and *Water Bottel* are kept as recorded.")

with tab_wh:
    wh = warehouse.rename(columns={"head": "Service", "shiprocket_price": "Shiprocket",
                                   "increff_price": "Increff (as recorded)",
                                   "increff_price_numeric": "Increff (numeric)"})
    wh["Comparable"] = wh["Increff (numeric)"].notna()
    ui.table(wh[["Service", "Shiprocket", "Increff (as recorded)", "Increff (numeric)", "Comparable"]],
             column_config={"Shiprocket": st.column_config.NumberColumn(format="₹%.2f"),
                            "Increff (numeric)": st.column_config.NumberColumn(format="%.2f")})
    comp = wh[wh["Comparable"]].melt(id_vars="Service", value_vars=["Shiprocket", "Increff (numeric)"],
                                     var_name="Provider", value_name="Price")
    comp["Provider"] = comp["Provider"].str.replace(" (numeric)", "", regex=False)
    with ui.card("fin-wh"):
        ui.chart(ch.bar(comp, "Service", "Price", "Per-unit price, comparable services only", color="Provider",
                        value_format=",.2f", y_title="Price per unit", height=340,
                        color_map={"Shiprocket": ch.PALETTE[0], "Increff": ch.PALETTE[1]}),
                 key="fin_wh", filename="warehouse_tariffs")
    ui.note("Storage is billed per CFT by Shiprocket but per day by Increff, so it cannot be compared. Units "
            "and billing bases are not documented for every row; no overall cost advantage should be claimed.",
            "limitation")

with tab_pnl:
    st.caption("Descriptive reference from the pricing EDA (notebook section 6.3). The separate price-change "
               "analysis was judged uninformative and is not shown.")
    tp = d.tp_relationship(may, pnl)
    cons = d.marketplace_consistency(may, pnl)
    ui.kpi_cards([
        {"label": "SKUs", "value": fmt_int(len(pnl))},
        {"label": "Median TP 1", "value": fmt_num(pnl["tp_1"].median(), 0)},
        {"label": "Median TP 2", "value": fmt_num(pnl["tp_2"].median(), 0)},
        {"label": "TP 2 = 81% of TP 1", "value": fmt_pct(tp["ratio_exact_81_pct"], 1),
         "help": f"{tp['ratio_exact_81']:,} of {tp['ratio_comparable']:,} comparable SKUs."},
        {"label": "May TP = TP 1", "value": fmt_pct(tp["tp_identical"] / tp["tp_comparable"] * 100, 1),
         "help": f"The TP in the May 2022 file equals TP 1 here for {tp['tp_identical']:,} of "
                 f"{tp['tp_comparable']:,} comparable SKUs."},
    ], columns=5)
    c1, c2 = st.columns(2, gap="medium")
    with c1, ui.card("fin-tp"):
        long = pnl[["tp_1", "tp_2"]].melt(var_name="Field", value_name="TP").dropna()
        long["Field"] = long["Field"].map({"tp_1": "TP 1", "tp_2": "TP 2"})
        ui.chart(ch.box(long, "Field", "TP", "TP distribution", y_title="TP",
                        height=340), key="fin_tp_box", filename="transfer_price")
    with c2, ui.card("fin-tpcat"):
        cat = tp["by_category"].copy()
        cat["category"] = cat["category"].astype(str).replace("Nill", "None ('Nill')")
        ui.chart(ch.bar(cat, "category", "median_tp_1", "Median TP 1 by category", y_title="Median TP 1",
                        height=340), key="fin_tp_cat", filename="tp_by_category")
    ui.card_title("Marketplace prices: May 2022 vs P&L 2021 (per SKU)")
    ui.table(cons.assign(price_column=cons["price_column"].map(price_label)),
             column_config={"price_column": "Price field", "comparable_skus": "Comparable SKUs",
                                  "identical": "Identical", "different": "Different",
                                  "match_pct": st.column_config.ProgressColumn("Match %", format="%.1f%%",
                                                                               min_value=0, max_value=100)})
    with st.expander("Price field completeness (P&L 2021)"):
        quality = d.price_quality(pnl, ["tp_1", "tp_2", "mrp_old", "final_mrp_old"] + MARKETPLACE_COLS, "P&L 2021")
        ui.table(quality.drop(columns="dataset").assign(price_column=quality["price_column"].map(price_label)),
                 column_config={"price_column": "Price field"} | {c: c.title() for c in
                                ("valid", "missing", "zero", "negative", "min", "median", "max")})
    ui.note("What TP 1 and TP 2 stand for is unclear: the notebook reads TP as transfer price, the Kaggle page "
            "describes them as prices on a first and second third-party platform. The 81% relationship is reported "
            "as a numerical pattern, not as a discount, margin or cost.", "limitation")
