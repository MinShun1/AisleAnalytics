"""Project-wide paths and constants.

Every path is resolved relative to this file, so the app works from any
working directory and on any machine.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "Data"
RAW_DIR = DATA_DIR / "1_Raw"
PROCESSED_DIR = DATA_DIR / "2_Processed"

ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"
MODELS_DIR = ARTIFACTS_DIR / "models"
RESULTS_DIR = ARTIFACTS_DIR / "results"

TESTS_DIR = PROJECT_ROOT / "tests"
REFERENCE_VALUES = TESTS_DIR / "reference_values.json"

# The seven Kaggle files (matched loosely by src/data/loader.py; the raw data
# is not committed — see README).
RAW_FILES = {
    "amazon": "Amazon Sale Report.csv",
    "warehouse": "Cloud Warehouse Compersion Chart.csv",
    "expense": "Expense IIGF.csv",
    "international": "International sale Report.csv",
    "may_2022": "May-2022.csv",
    "pnl_2021": "P  L March 2021.csv",
    "product": "Sale Report.csv",
}

KAGGLE_URL = (
    "https://www.kaggle.com/datasets/thedevastator/"
    "unlock-profits-with-e-commerce-sales-data"
)

# ---------------------------------------------------------------------------
# Analytical constants (taken verbatim from the notebook)
# ---------------------------------------------------------------------------
RANDOM_STATE = 42
ALPHA = 0.05

# Section 6 of Data Integration: International main table ends at row 18634.
INTERNATIONAL_MAIN_TABLE_ROWS = 18635
INTERNATIONAL_KEY_COLS = ["date", "customer", "style", "sku", "size"]

MARKETPLACE_COLS = [
    "ajio_mrp",
    "amazon_mrp",
    "amazon_fba_mrp",
    "flipkart_mrp",
    "limeroad_mrp",
    "myntra_mrp",
    "paytm_mrp",
    "snapdeal_mrp",
]

UNRESOLVED_STATUSES = ["Pending", "Pending - Waiting for Pick Up", "Shipping"]

# Experiment 1 temporal split (cell 204)
EXP1_CUTOFF = "2022-05-31"
# Experiment 1.1 temporal split (cells 218 / 227)
EXP11_SPLITS = {
    "train": ("2022-04-01", "2022-04-30"),
    "validation": ("2022-05-01", "2022-05-31"),
    "test": ("2022-06-01", "2022-06-30"),
}
EXP11_TARGET_CANCEL_RATE = 0.35  # notebook comment says "70:30"; code uses 65:35

STATE_MAPPING = {
    "RAJSHTHAN": "RAJASTHAN",
    "ORISSA": "ODISHA",
    "PB": "PUNJAB",
    "RJ": "RAJASTHAN",
    "PUNJAB/MOHALI/ZIRAKPUR": "PUNJAB",
}

INTL_SIZE_GROUPS = {
    "XS": "Standard", "S": "Standard", "M": "Standard", "L": "Standard",
    "XL": "Standard", "XXL": "Standard", "XXXL": "Standard",
    "4XL": "Extended", "5XL": "Extended", "6XL": "Extended",
    "Free": "Free Size",
}

# ---------------------------------------------------------------------------
# Presentation layer (dashboard only — the notebook reproduction above is
# untouched; these mappings are applied in src/data/views.py)
# ---------------------------------------------------------------------------
# Superset of STATE_MAPPING: spelling variants and state codes found in
# Amazon `ship-state`, mapped to one display name per state/UT.
DISPLAY_STATE_MAPPING = {
    **STATE_MAPPING,
    "RAJSTHAN": "RAJASTHAN",
    "PONDICHERRY": "PUDUCHERRY",
    "NEW DELHI": "DELHI",
    "NL": "NAGALAND",
    "AR": "ARUNACHAL PRADESH",
    "DADRA AND NAGAR": "DADRA AND NAGAR HAVELI",
    "APO": "APO (ARMY POST OFFICE)",
}

# Amazon order status -> business outcome. Every order carries exactly one
# status (verified), so outcomes are unambiguous at order level.
#
# Delivery progress is only reported for Merchant-fulfilled (Easy Ship) orders.
# Amazon-fulfilled orders stop at the bare status "Shipped": no delivery and no
# return is ever recorded for them, so they get their own outcome and are kept
# out of the return-rate denominator.
OUTCOME_BY_STATUS = {
    "Shipped - Delivered to Buyer": "Delivered",
    "Shipped": "Shipped, untracked",
    "Shipped - Picked Up": "In transit",
    "Shipped - Out for Delivery": "In transit",
    "Shipped - Returned to Seller": "Returned",
    "Shipped - Returning to Seller": "Returned",
    "Shipped - Rejected by Buyer": "Returned",
    "Shipped - Lost in Transit": "Lost / damaged",
    "Shipped - Damaged": "Lost / damaged",
    "Cancelled": "Cancelled",
    "Pending": "Pending",
    "Pending - Waiting for Pick Up": "Pending",
    "Shipping": "Pending",   # courier status 'Unshipped' for all 8 rows
}
OUTCOME_ORDER = ["Delivered", "In transit", "Shipped, untracked", "Pending", "Returned",
                 "Lost / damaged", "Cancelled"]
# Outcomes whose value is lost: excluded from *net* order value. Everything
# else is "retained" (it may still be pending or on its way).
LOST_OUTCOMES = ["Cancelled", "Returned", "Lost / damaged"]
# Shipped orders whose delivery is tracked: the denominator of the return rate.
TRACKED_OUTCOMES = ["Delivered", "In transit", "Returned", "Lost / damaged"]

# An edge day with fewer orders than this share of the median day is treated
# as a partial export day (31 Mar and 29 Jun 2022 in this dataset).
PARTIAL_DAY_THRESHOLD = 0.6

AMAZON_SIZE_ORDER = ["XS", "S", "M", "L", "XL", "XXL", "3XL", "4XL", "5XL", "6XL", "Free"]
INVENTORY_SIZE_ORDER = ["XS", "S", "M", "L", "XL", "XXL", "XXXL", "4XL", "5XL", "6XL", "FREE"]
INTL_SIZE_ORDER = ["XS", "S", "M", "L", "XL", "XXL", "XXXL", "4XL", "5XL", "6XL", "Free", "S TO XXL"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# Minimum volume before a segment's rate is ranked (small groups are noisy).
DEFAULT_MIN_ORDERS = 200

# ---------------------------------------------------------------------------
# Interpreter check (warn only)
# ---------------------------------------------------------------------------
TARGET_PYTHON = (3, 12)

if sys.version_info[:2] != TARGET_PYTHON:
    warnings.warn(
        f"This project targets Python {TARGET_PYTHON[0]}.{TARGET_PYTHON[1]} "
        f"(the notebook's environment); you are running "
        f"{sys.version_info.major}.{sys.version_info.minor}. "
        "Results may differ slightly.",
        RuntimeWarning,
        stacklevel=2,
    )
