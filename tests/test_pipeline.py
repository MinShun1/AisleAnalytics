"""The reproduced pipeline must match the notebook's saved outputs."""
import pytest

from src.analysis import descriptive as d
from src.data.validation import dataset_checks


def test_dataset_reconciliation(data):
    failed = [c.as_row() for c in dataset_checks(data) if not c.ok]
    assert not failed, failed


def test_no_absolute_or_kaggle_paths():
    from src import config
    assert config.RAW_DIR.is_relative_to(config.PROJECT_ROOT)


def test_order_level_cancel_rates(data, ref):
    out = d.order_level_cancellation(data.amazon).set_index("fulfilment")
    for k, v in ref["descriptive"]["amazon_order_cancel_rate_pct"].items():
        assert out.loc[k, "order_cancel_pct"] == pytest.approx(v, abs=0.01)


def test_customer_concentration(data, ref):
    cust = d.customer_summary(data.international)
    for n, v in ref["descriptive"]["intl_top_customer_share_pct"].items():
        assert d.top_n_share(cust, int(n)) == pytest.approx(v, abs=0.01)


def test_product_concentration(data, ref):
    cat = d.inventory_by(data.product, "category").set_index("category")
    assert cat.loc["KURTA", "stock_share_pct"] == pytest.approx(
        ref["descriptive"]["product_kurta_stock_share_pct"], abs=0.01)
    assert data.product["design_no."].nunique() == ref["descriptive"]["product_unique_designs"]
    assert d.duplicated_skus(data.product)["sku_standardized"].nunique() == 4


def test_expense_reconciliation(data, ref):
    r = d.expense_reconciliation(data.expense_detail)
    exp = ref["descriptive"]["expense_reconciliation"]
    assert (r["gross_expense"], r["pending_amount"], r["net_expense"], r["recorded_summary"]) == (
        exp["gross"], exp["pending"], exp["net"], exp["summary"])


def test_tp_relationship(data, ref):
    r = d.tp_relationship(data.may_2022, data.pnl_2021)
    assert r["ratio_comparable"] == ref["descriptive"]["tp2_tp1_comparable"]
    assert r["ratio_exact_81"] == ref["descriptive"]["tp2_tp1_exact_81pct"]
    assert r["tp_identical"] == r["tp_comparable"] == 1324


def test_no_cross_dataset_mutation(data):
    # Analyses must not alter the source frames (non-destructive copies).
    before = data.amazon.shape
    d.amazon_breakdown(data.amazon, "Category")
    assert data.amazon.shape == before
