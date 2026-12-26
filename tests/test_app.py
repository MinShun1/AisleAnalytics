"""Headless app tests: every page renders, the entry point runs, filters and
presets change the numbers, reset works, empty selections warn, and pages
degrade gracefully when offline result artifacts are missing."""
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
PAGES = sorted((ROOT / "app_pages").glob("*.py"))
TIMEOUT = 180


def _run(page: str | Path) -> AppTest:
    at = AppTest.from_file(str(ROOT / page), default_timeout=TIMEOUT)
    at.run()
    return at


def _exceptions(at: AppTest) -> list[str]:
    return [e.value for e in at.exception]


def _metric(at: AppTest, label: str):
    return next(m for m in at.metric if m.label == label)


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_page_renders(page, data):
    at = _run(page)
    assert not at.exception, _exceptions(at)
    assert at.markdown, "page rendered no content"


def test_entrypoint_runs(data):
    at = _run("app.py")
    assert not at.exception, _exceptions(at)
    assert any(m.label == "Net order value" for m in at.metric)


def test_amazon_filter_changes_kpis(data):
    at = _run("app_pages/2_Sales_Performance.py")
    before = _metric(at, "Orders").value
    at.multiselect(key="f_amz_fulfilment").select("Merchant")
    at.run()
    assert not at.exception, _exceptions(at)
    assert _metric(at, "Orders").value != before


def test_period_preset_sets_range_and_enables_deltas(data):
    at = _run("app_pages/1_Executive_Overview.py")
    assert not _metric(at, "Net order value").delta              # all data: no comparison period
    at.selectbox(key="f_amz_preset").select("May 2022")
    at.run()
    assert not at.exception, _exceptions(at)
    start, end = at.date_input(key="f_amz_dates").value
    assert (str(start), str(end)) == ("2022-05-01", "2022-05-31")
    assert _metric(at, "Net order value").delta == "-11.5%"      # per day, vs April


def test_reset_clears_filters(data):
    at = _run("app_pages/1_Executive_Overview.py")
    full = _metric(at, "Orders").value
    at.multiselect(key="f_amz_category").select("Set")
    at.selectbox(key="f_amz_preset").select("June 2022 (to 29 Jun)")
    at.run()
    assert _metric(at, "Orders").value != full
    at.button(key="amz_reset").click()
    at.run()
    assert not at.exception, _exceptions(at)
    assert _metric(at, "Orders").value == full
    assert at.multiselect(key="f_amz_category").value == []


def test_empty_selection_warns_instead_of_failing(data):
    at = _run("app_pages/4_Orders_Cancellations.py")
    at.multiselect(key="f_amz_category").select("Dupatta")
    at.multiselect(key="f_amz_outcome").select("Returned")
    at.run()
    assert not at.exception, _exceptions(at)
    assert any("No records match" in w.value for w in at.warning)


def test_driver_controls_rerun(data):
    at = _run("app_pages/4_Orders_Cancellations.py")
    at.selectbox(key="oc_dim").select("fulfilment")
    at.slider(key="oc_min").set_value(1000)
    at.run()
    assert not at.exception, _exceptions(at)


def test_experiment_toggle(data):
    at = _run("app_pages/4_Orders_Cancellations.py")
    at.radio(key="amz_exp").set_value(at.radio(key="amz_exp").options[1])
    at.run()
    assert not at.exception, _exceptions(at)


def test_wholesale_customer_filter_changes_kpis(data):
    at = _run("app_pages/5_International_Customers.py")
    before = _metric(at, "Customers").value
    first = at.multiselect(key="f_intl_customers").options[0]
    at.multiselect(key="f_intl_customers").select(first)
    at.run()
    assert not at.exception, _exceptions(at)
    assert _metric(at, "Customers").value == "1" != before


def test_pages_degrade_without_artifacts(data, tmp_path, monkeypatch):
    """With no offline results, statistical/ML sections show guidance, not errors."""
    from src.models import artifacts as art
    monkeypatch.setattr(art, "RESULTS_DIR", tmp_path)
    st.cache_resource.clear()
    try:
        for page in ["app_pages/1_Executive_Overview.py", "app_pages/4_Orders_Cancellations.py",
                     "app_pages/5_International_Customers.py", "app_pages/7_Data_Quality_Methodology.py"]:
            at = _run(page)
            assert not at.exception, (page, _exceptions(at))
            assert any("not available" in i.value for i in at.info), page
    finally:
        st.cache_resource.clear()
