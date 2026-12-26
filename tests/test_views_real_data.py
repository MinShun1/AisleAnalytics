"""The dashboard's presentation view must be a faithful re-labelling of the
reproduced notebook data: no rows lost, no value changed, every status
mapped, and headline KPIs consistent with the original descriptive code."""
import pytest

from src.analysis import amazon as am
from src.analysis import descriptive as d
from src.config import OUTCOME_BY_STATUS
from src.data import views


@pytest.fixture(scope="module")
def view(data):
    return views.amazon_view(data.amazon)


def test_view_preserves_rows_and_amounts(data, view):
    assert len(view) == len(data.amazon)
    assert view["amount"].sum() == pytest.approx(data.amazon["Amount"].sum())
    assert view["order_id"].nunique() == data.amazon["Order ID"].nunique()


def test_every_status_is_mapped(data):
    assert set(data.amazon["Status"].dropna()) <= set(OUTCOME_BY_STATUS)


def test_every_order_has_one_status(data):
    per_order = data.amazon.groupby("Order ID")["Status"].nunique()
    assert (per_order == 1).all()


def test_kpis_agree_with_original_descriptive_functions(data, view):
    k = am.kpis(view)
    orig = d.amazon_kpis(data.amazon)
    assert k["orders"] == orig["unique_orders"]
    assert k["gross_value"] == pytest.approx(orig["recorded_amount"])
    order_level = d.order_level_cancellation(data.amazon)
    expected_rate = order_level["cancelled_orders"].sum() / order_level["unique_orders"].sum()
    assert k["cancel_rate"] == pytest.approx(expected_rate)


def test_returns_are_only_tracked_for_merchant_orders(view):
    """The reason the return rate excludes untracked orders. If a refreshed
    export starts tracking Amazon-fulfilled orders, revisit OUTCOME_BY_STATUS."""
    tracked = view.loc[view["is_tracked"], "fulfilment"].astype(str).unique().tolist()
    untracked = view.loc[view["outcome"] == "Shipped, untracked", "fulfilment"].astype(str).unique().tolist()
    assert tracked == ["Merchant"] and untracked == ["Amazon"]


def test_partial_export_days(view):
    assert {str(d.date()) for d in am.partial_edge_days(view)} == {"2022-03-31", "2022-06-29"}


def test_state_normalisation_merges_variants(view):
    states = set(view["state"].astype(str))
    for variant in ["Rajshthan", "Rj", "Orissa", "Pb", "New Delhi", "Pondicherry", "Nl", "Ar"]:
        assert variant not in states
    assert {"Rajasthan", "Odisha", "Punjab", "Delhi", "Puducherry"} <= states
