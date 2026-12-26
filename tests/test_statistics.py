"""Hypothesis tests must reproduce the notebook's printed results."""
import pytest

from src.analysis import statistical as stats
from src.models.cancellation import build_exp1_dataset


@pytest.fixture(scope="module")
def exp1_ml(data):
    return build_exp1_dataset(data.amazon)


def test_fulfilment_chi2(exp1_ml, ref):
    r = ref["statistical"]["fulfilment_chi2"]
    out = stats.fulfilment_cancellation_chi2(exp1_ml)
    assert out["contingency"].loc["Amazon"].tolist() == r["contingency"]["Amazon"]
    assert out["contingency"].loc["Merchant"].tolist() == r["contingency"]["Merchant"]
    assert out["chi2"] == pytest.approx(r["chi2"], abs=5e-5)
    assert out["cramers_v"] == pytest.approx(r["cramers_v"], abs=5e-5)


def test_amount_kruskal(data, ref):
    r = ref["statistical"]["amount_kruskal"]
    out = stats.amount_by_category_kruskal(data.amazon_source)
    assert (out["n"], out["k"]) == (r["n"], r["k"])
    assert out["H"] == pytest.approx(r["H"], abs=5e-5)
    assert out["epsilon_squared"] == pytest.approx(r["epsilon_squared"], abs=5e-5)
    assert out["dunn_significant_pairs"] == r["significant_pairs"]


def test_international_tests(data, ref):
    r = ref["statistical"]
    sp = stats.frequency_rate_spearman(data.international)
    assert sp["rho"] == pytest.approx(r["intl_spearman"]["rho"], abs=5e-5)
    assert not sp["reject_h0"]
    ks = stats.rate_by_size_group_kruskal(data.international)
    assert ks["H"] == pytest.approx(r["intl_size_kruskal"]["H"], abs=5e-5)
    counts = ks["summary"]["transaction_count"].to_dict()
    assert counts == r["intl_size_kruskal"]["group_counts"]
