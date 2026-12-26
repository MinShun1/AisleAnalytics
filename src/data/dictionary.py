"""Data dictionary and KPI glossary shown on the Data Quality page.

The Kaggle page gives a one-line description for some columns. The text below
extends it with what the values show; where a meaning is unclear this is
stated rather than guessed.
"""
from __future__ import annotations

DATASET_INFO = {
    "amazon": ("Amazon Sale Report.csv", "Amazon.in order lines (one row per order line)."),
    "international": ("International sale Report.csv",
                      "International wholesale transactions (main table, de-duplicated)."),
    "international_full": ("International sale Report.csv", "International main table before de-duplication."),
    "product": ("Sale Report.csv", "Inventory snapshot by SKU (snapshot date not stated)."),
    "may_2022": ("May-2022.csv", "Marketplace price list (May 2022)."),
    "pnl_2021": ("P  L March 2021.csv", "Marketplace price list with two TP prices (March 2021)."),
    "received_amount": ("Expense IIGF.csv", "Money received (left block of the expense file)."),
    "expense_detail": ("Expense IIGF.csv", "Expense items (right block of the expense file)."),
    "warehouse_pricing": ("Cloud Warehouse Compersion Chart.csv", "Warehouse service tariffs: Shiprocket vs Increff."),
}

COLUMN_DESCRIPTIONS = {
    "amazon": {
        "Order ID": "Amazon order identifier; an order can span several lines.",
        "Date": "Order date (parsed with the validated format %m-%d-%y).",
        "Status": "Order status at report time, grouped into outcomes in the dashboard.",
        "Fulfilment": "Amazon-fulfilled or Merchant-fulfilled (shipped with 'Easy Ship').",
        "Sales Channel ": "Amazon.in or Non-Amazon (raw name has a trailing space).",
        "ship-service-level": "Expedited or Standard shipping.",
        "Style": "Product style (design) code.",
        "sku": "Stock-keeping unit: style × size (and colour code).",
        "Category": "Product category (e.g. Set, Kurta, Western Dress).",
        "Size": "Garment size (XS … 6XL, Free).",
        "ASIN": "Amazon Standard Identification Number.",
        "Courier Status": "Shipped / Unshipped / Cancelled; missing for many cancelled lines.",
        "Qty": "Quantity on the line; 0 almost exclusively on cancelled lines.",
        "currency": "INR where Amount is present.",
        "Amount": "Line value in INR; missing mostly on cancelled lines (never imputed).",
        "ship-city": "Destination city (upper-cased).",
        "ship-state": "Destination state (spelling variants normalised in the dashboard view).",
        "ship-postal-code": "Destination PIN code.",
        "ship-country": "Destination country (IN).",
        "promotion-ids": "Promotion identifiers; rarely present on cancelled lines.",
        "B2B": "True for business customers.",
        "fulfilled-by": "'Easy Ship' for Merchant-fulfilled lines; empty for Amazon-fulfilled by design.",
        "sku_standardized": "Upper-cased, trimmed SKU (added in cleaning).",
    },
    "international": {
        "date": "Transaction date.",
        "months": "Month label from the source (matches the date for every row).",
        "customer": "Wholesale customer name.",
        "style": "Product style code.",
        "sku": "SKU; missing for all April–May 2022 records.",
        "size": "Garment size.",
        "pcs": "Pieces.",
        "rate": "Price per piece (currency not stated).",
        "gross_amt": "Gross amount as recorded: equal to pcs × rate for most rows, lower for the rest.",
        "sku_standardized": "Upper-cased, trimmed SKU (added in cleaning).",
    },
    "product": {
        "sku": "SKU code (#REF! values set to missing).",
        "design_no.": "Design number.",
        "stock": "Units in stock at snapshot time.",
        "category": "Product category (upper-cased).",
        "size": "Garment size.",
        "color": "Colour (upper-cased).",
        "sku_standardized": "Upper-cased, trimmed SKU (added in cleaning).",
    },
}

KPI_GLOSSARY = [
    ("Gross order value", "Σ Amount over all order lines", "Includes cancelled and returned lines. Missing "
     "Amount values are excluded (never imputed)."),
    ("Net order value", "Σ Amount over lines whose outcome is not Cancelled, Returned or Lost / damaged",
     "Pending, in-transit and untracked lines are included. An upper bound: returns of "
     "Amazon-fulfilled orders are not in the report."),
    ("Orders", "Count of distinct Order IDs", "Every order has exactly one status, fulfilment type and date."),
    ("Units sold", "Σ Qty on lines not cancelled, returned or lost", "Cancelled lines mostly carry Qty 0."),
    ("Average order value (AOV)", "Net order value ÷ orders not cancelled, returned or lost",
     "Includes the few shipped orders recorded "
     "with an Amount of 0 or none, which lowers it slightly."),
    ("Cancellation rate", "Cancelled orders ÷ orders", "Order level. Rates by line-level dimensions count an "
     "order in every group it has lines in."),
    ("Return rate", "Returned orders ÷ tracked orders", "Tracked = shipped orders with delivery tracking "
     "(Delivered, In transit, Returned, Lost / damaged). Only Merchant-fulfilled orders are tracked; Amazon-"
     "fulfilled orders stop at 'Shipped' and are left out."),
    ("Value lost", "1 − net ÷ gross order value",
     "Share of recorded value on cancelled, returned or lost lines. A lower bound: many "
     "cancelled lines have no Amount."),
    ("Period comparison", "A calendar month vs the month before; any other range vs the equal-length range before it",
     "Values, orders and units compare daily averages over full days. Shown only when complete data covers the "
     "earlier period."),
    ("Full day", "A day that is not a truncated edge of the export",
     "An edge day with under 60% of the median day's orders is treated as partial."),
    ("95% confidence interval", "Wilson score interval for a proportion", "Used on segment rates; robust for "
     "small samples and rates near 0."),
    ("Days of cover", "Snapshot stock ÷ average daily units sold in the period", "Exploratory; the snapshot date "
     "is not stated."),
    ("Top-N share / Pareto", "Cumulative share of value from items ranked by value", ""),
    ("Gross amount (wholesale)", "Σ gross_amt after de-duplication", "Currency not stated in the source."),
    ("Repeat customer", "Wholesale customer with purchases in ≥ 2 months", ""),
]

METHODOLOGY_NOTES = [
    ("Amazon cleaning", "The notebook re-assigned the raw Amazon frame (cell 108), discarding earlier renaming "
     "and an amount = 0 fill. All notebook analyses — and their reproduction here — keep raw column names and "
     "missing Amount values. The dashboard adds a separate tidy view with normalised labels; the reproduction "
     "frames are untouched."),
    ("International main table", "Only rows 0–18,634 are the transaction table; later rows are other tables "
     "appended to the same CSV."),
    ("International de-duplication", "Rows with the same date, customer, style, SKU and size are treated as "
     "duplicates (first kept; rows with a missing key component kept). An analytical assumption: there is no "
     "transaction ID."),
    ("Product inventory", "Empty rows and exact duplicates removed; #REF! becomes missing; SKUs that appear twice "
     "with different attributes are kept."),
    ("Expense file", "The subtotal row is removed; the final unlabelled row is the recorded summary (gross − "
     "pending = net), following the notebook's reconciliation."),
    ("Joins", "The notebook analyses datasets separately. The dashboard adds one exploratory join: Amazon SKUs "
     "to the inventory snapshot (exact SKU match), clearly labelled."),
    ("Product clustering", "Clusters the May-2022 pricing SKUs with complete marketplace prices, not the "
     "inventory table."),
    ("Experiment 1.1", "Undersamples April to 65:35 (the notebook comment says 70:30; the code uses a 35% "
     "cancellation share) and was evaluated on the May validation month only."),
    ("Notebook text inconsistency", "The notebook's written Dunn summary says 24/28 category pairs differ; its "
     "printed table shows 25/28. The dashboard follows the printed result."),
    ("Delivery tracking", "Delivered, returned and lost statuses exist only for Merchant-fulfilled (Easy Ship) "
     "orders. Amazon-fulfilled orders stop at 'Shipped'. They form their own outcome and are excluded from the "
     "return rate; counting them as 'not returned' would understate returns several times over."),
    ("Partial export days", "The first and last day of the Amazon report hold far fewer orders than a normal day. "
     "They stay in totals but are excluded from daily averages, weekday profiles and period comparisons."),
    ("Promotion ids", "Nearly every shipped Merchant line carries a promotion id, some Amazon lines do and almost no "
     "cancelled line does. Promotions are therefore never compared on cancellation, and the promotion insight "
     "compares order value within Amazon-fulfilled orders only."),
]
