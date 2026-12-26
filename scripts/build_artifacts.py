"""Build every artifact the dashboard needs, then reconcile against the notebook.

    python scripts/build_artifacts.py            # full build (several minutes)
    python scripts/build_artifacts.py --skip-models   # data + statistics only

Steps
  1. Read the raw zip and reproduce the notebook's preprocessing.
  2. Save processed DataFrames to Data/2_Processed/.
  3. Re-run the statistical tests and all model experiments with the
     notebook's exact configurations, splits and seeds.
  4. Save tables/metadata to artifacts/results/ and models to artifacts/models/.
  5. Print a reconciliation report: reproduced value vs. the notebook's saved
     output (tests/reference_values.json). Differences are reported, never hidden.
"""
from __future__ import annotations

import argparse
import sys
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from src.analysis import statistical as stats  # noqa: E402
from src.config import RESULTS_DIR, STATE_MAPPING  # noqa: E402
from src.data.loader import DatasetNotFoundError, read_raw  # noqa: E402
from src.data.preprocessing import build_analysis_data  # noqa: E402
from src.data.validation import Check, dataset_checks, load_reference, to_frame  # noqa: E402
from src.models import artifacts as art  # noqa: E402
from src.models.cancellation import (  # noqa: E402
    ExperimentResult,
    build_exp1_dataset,
    run_experiment_1,
    run_experiment_11,
)
from src.models.clustering import run_pricing_clustering  # noqa: E402
from src.models.forecasting import run_forecasting  # noqa: E402
from src.models.segmentation import run_segmentation  # noqa: E402

warnings.filterwarnings("ignore", category=FutureWarning)

SAVE_MODELS = False  # set from --save-models in main()


def tol(decimals: int) -> float:
    """Tolerance for a value the notebook printed with `decimals` places."""
    return 0.5 * 10 ** (-decimals) + 1e-9


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------------------
def build_statistics(data, exp1_ml, april_features, rare_states, ref) -> list[Check]:
    log("Statistical tests ...")
    chi = stats.fulfilment_cancellation_chi2(exp1_ml)
    kw = stats.amount_by_category_kruskal(data.amazon_source)
    sp = stats.frequency_rate_spearman(data.international)
    ks = stats.rate_by_size_group_kruskal(data.international)
    screening = stats.feature_screening(april_features)
    state = stats.ship_state_grouped_chi2(april_features, rare_states, STATE_MAPPING)

    art.save_bundle("statistical", {
        "chi2_contingency": chi["contingency"], "chi2_expected": chi["expected"],
        "chi2_row_pct": chi["row_pct"],
        "kw_amount_summary": kw["summary"], "kw_amount_dunn": kw["dunn_matrix"],
        "kw_amount_pairs": kw["dunn_pairs"], "kw_amount_sample": kw["sample"],
        "spearman_customers": sp["customers"],
        "kw_size_summary": ks["summary"], "kw_size_dunn": ks["dunn_matrix"],
        "kw_size_pairs": ks["dunn_pairs"], "kw_size_sample": ks["sample"],
        "feature_screening": screening,
    }, {
        "chi2": {k: chi[k] for k in ("chi2", "p_value", "dof", "cramers_v", "min_expected", "n", "reject_h0")},
        "kw_amount": {k: kw[k] for k in ("H", "p_value", "n", "k", "epsilon_squared", "reject_h0",
                                          "dunn_significant_pairs", "dunn_total_pairs")},
        "spearman": {k: sp[k] for k in ("rho", "p_value", "n", "reject_h0")},
        "kw_size": {k: ks[k] for k in ("H", "p_value", "n", "k", "epsilon_squared", "reject_h0",
                                        "dunn_significant_pairs", "dunn_total_pairs")},
        "ship_state": state, "rare_states": rare_states,
    })

    r = ref["statistical"]
    rate = chi["row_pct"][1]
    cont = chi["contingency"]
    pair = ks["dunn_matrix"].loc["Extended", "Standard"]
    return [
        Check("stats", "chi2 contingency Amazon", r["fulfilment_chi2"]["contingency"]["Amazon"],
              cont.loc["Amazon"].tolist()),
        Check("stats", "chi2 contingency Merchant", r["fulfilment_chi2"]["contingency"]["Merchant"],
              cont.loc["Merchant"].tolist()),
        Check("stats", "chi2 statistic", r["fulfilment_chi2"]["chi2"], chi["chi2"], tol(4)),
        Check("stats", "chi2 Cramer's V", r["fulfilment_chi2"]["cramers_v"], chi["cramers_v"], tol(4)),
        Check("stats", "cancel rate Amazon %", r["fulfilment_chi2"]["cancel_rate_pct"]["Amazon"], rate["Amazon"], tol(2)),
        Check("stats", "cancel rate Merchant %", r["fulfilment_chi2"]["cancel_rate_pct"]["Merchant"], rate["Merchant"], tol(2)),
        Check("stats", "KW amount n", r["amount_kruskal"]["n"], kw["n"]),
        Check("stats", "KW amount H", r["amount_kruskal"]["H"], kw["H"], tol(4)),
        Check("stats", "KW amount epsilon^2", r["amount_kruskal"]["epsilon_squared"], kw["epsilon_squared"], tol(4)),
        Check("stats", "Dunn significant pairs", r["amount_kruskal"]["significant_pairs"], kw["dunn_significant_pairs"]),
        Check("stats", "Spearman rho", r["intl_spearman"]["rho"], sp["rho"], tol(4)),
        Check("stats", "Spearman p", r["intl_spearman"]["p_value"], sp["p_value"], 1e-8),
        Check("stats", "KW size H", r["intl_size_kruskal"]["H"], ks["H"], tol(4)),
        Check("stats", "KW size epsilon^2", r["intl_size_kruskal"]["epsilon_squared"], ks["epsilon_squared"], tol(4)),
        Check("stats", "Dunn Extended-Standard p", r["intl_size_kruskal"]["dunn_extended_standard"], float(pair), tol(6)),
        Check("stats", "Screening significant features", r["feature_screening"]["n_significant"],
              int(screening["Significant"].sum())),
        Check("stats", "Screening Fulfilment V", r["feature_screening"]["fulfilment_cramers_v"],
              float(screening.set_index("Feature").loc["Fulfilment", "Effect_Size"]), tol(6)),
        Check("stats", "Ship-state chi2", r["ship_state_chi2"]["chi2"], state["chi2"], tol(6)),
        Check("stats", "Ship-state V", r["ship_state_chi2"]["cramers_v"], state["cramers_v"], tol(6)),
    ]


def save_experiment(bundle: str, res: ExperimentResult) -> None:
    art.save_bundle(bundle, {
        "metrics": res.metrics, "predictions": res.predictions, "split_summary": res.split_summary,
    }, {
        "name": res.name, "eval_split": res.eval_split,
        "confusion_matrices": res.confusion_matrices, "reports": res.reports,
        "models": res.metrics["Model"].tolist(),
        "positive_rate": float(res.predictions["cancelled"].mean()),
        **{k: v for k, v in res.extras.items() if isinstance(v, (int, float, str, list))},
    })
    if SAVE_MODELS:
        art.save_models(bundle, res.models)


def experiment_checks(area: str, res: ExperimentResult, ref_block: dict) -> list[Check]:
    checks = []
    m = res.metrics.set_index("Model")
    for model, metrics in ref_block["metrics"].items():
        for metric, expected in metrics.items():
            checks.append(Check(area, f"{model} | {metric}", expected, float(m.loc[model, metric]), tol(4)))
    for model, cm in ref_block.get("confusion_matrices", {}).items():
        checks.append(Check(area, f"{model} | confusion matrix", cm, res.confusion_matrices[model]))
    return checks


def build_models(data, ref) -> tuple[list[Check], pd.DataFrame, pd.DataFrame, list[str]]:
    t = time.time()
    log("Experiment 1 (10 models, test = June) ...")
    exp1 = run_experiment_1(data.amazon, log=log)
    save_experiment("cancellation_exp1", exp1)
    log(f"  done in {time.time() - t:.0f}s")

    t = time.time()
    log("Experiment 1.1 (6 models, validation = May) ...")
    exp11 = run_experiment_11(data.amazon, log=log)
    save_experiment("cancellation_exp11", exp11)
    log(f"  done in {time.time() - t:.0f}s")

    checks = experiment_checks("exp1", exp1, ref["cancellation_exp1"])
    checks += [Check("exp1", "test rows", ref["cancellation_exp1"]["test_rows"],
                     int(exp1.split_summary.set_index("split").loc["Test", "orders"]))]
    checks += experiment_checks("exp1.1", exp11, ref["cancellation_exp11"])
    checks += [Check("exp1.1", "balanced train rows", ref["cancellation_exp11"]["train_rows_balanced"],
                     int(exp11.split_summary.iloc[1]["orders"]))]
    return (checks, exp1.extras["dataset"], exp11.extras["april_features"],
            exp11.extras["rare_states"])


def build_segmentation(data, ref) -> list[Check]:
    log("Customer segmentation ...")
    seg = run_segmentation(data.international)
    art.save_bundle("segmentation", {
        "customers": seg["customers"], "profile": seg["profile"], "sweep": seg["sweep"],
        "heatmap": seg["heatmap"].rename_axis("feature"), "k6_sizes": seg["k6_sizes"],
    }, {"silhouette": seg["silhouette"], "cluster_names": seg["cluster_names"],
        "high_value_cluster": seg["high_value_cluster"]})
    if SAVE_MODELS:
        art.save_models("segmentation", {"kmeans_k2": seg["model"], "scaler": seg["scaler"]})

    r = ref["segmentation"]
    sweep = seg["sweep"].set_index("k")["silhouette"]
    prof = seg["profile"].set_index("cluster")
    checks = [Check("segmentation", f"silhouette k={k}", v, float(sweep.loc[int(k)]), tol(4))
              for k, v in r["silhouette_by_k"].items()]
    checks += [Check("segmentation", f"k=2 cluster {c} size", v, int(prof.loc[int(c), "customer_count"]))
               for c, v in r["k2_sizes"].items()]
    checks += [Check("segmentation", f"k=2 cluster {c} mean gross", v,
                     float(prof.loc[int(c), "total_gross_mean"]), tol(2))
               for c, v in r["k2_mean_gross"].items()]
    return checks


def build_forecasting(data, ref) -> list[Check]:
    log("Sales forecasting ...")
    fc = run_forecasting(data.international)
    art.save_bundle("forecasting", {
        "monthly": fc["monthly"], "series": fc["series"], "evaluation": fc["evaluation"],
        "summary": fc["summary"], "rolling": fc["rolling"],
    }, {"adf": fc["adf"], "n_months": fc["n_months"]})

    r = ref["forecasting"]
    s = fc["summary"].set_index("model")
    checks = [Check("forecasting", "complete months", r["n_months"], fc["n_months"])]
    for metric, col in [("MAE", "MAE"), ("RMSE", "RMSE"), ("MAPE", "MAPE (%)")]:
        checks += [Check("forecasting", f"{m} | {metric}", v, float(s.loc[m, col]), tol(2))
                   for m, v in r[metric].items()]
    checks += [Check("forecasting", "ADF statistic", r["adf_statistic"], fc["adf"]["statistic"], tol(6)),
               Check("forecasting", "ADF p-value", r["adf_p_value"], fc["adf"]["p_value"], tol(6))]
    return checks


def build_pricing_clustering(data, ref) -> list[Check]:
    log("Product price segmentation ...")
    pc = run_pricing_clustering(data.may_2022)
    art.save_bundle("pricing_clustering", {
        "products": pc["products"], "profile": pc["profile"], "sweep": pc["sweep"],
        "candidate_sizes": pc["candidate_sizes"], "category_pct": pc["category_pct"],
    }, {"silhouette": pc["silhouette"], "davies_bouldin": pc["davies_bouldin"],
        "pca_explained": pc["pca_explained"], "cluster_names": pc["cluster_names"],
        "ids_match_notebook": pc["ids_match_notebook"]})
    if SAVE_MODELS:
        art.save_models("pricing_clustering", {"kmeans_k5": pc["model"], "scaler": pc["scaler"],
                                               "pca": pc["pca"]})

    r = ref["pricing_clustering"]
    sweep = pc["sweep"].set_index("k")
    prof = pc["profile"].set_index("cluster")
    checks = [Check("pricing clustering", "SKUs clustered", r["n_skus"], len(pc["products"]))]
    checks += [Check("pricing clustering", f"silhouette k={k}", v, float(sweep.loc[int(k), "silhouette"]), tol(4))
               for k, v in r["silhouette_by_k"].items()]
    checks += [Check("pricing clustering", f"Davies-Bouldin k={k}", v,
                     float(sweep.loc[int(k), "davies_bouldin"]), tol(4))
               for k, v in r["davies_bouldin_by_k"].items()]
    checks += [Check("pricing clustering", f"k=5 cluster {c} size", v, int(prof.loc[int(c), "product_count"]))
               for c, v in r["k5_sizes"].items()]
    checks += [Check("pricing clustering", f"k=5 cluster {c} avg final MRP", v,
                     float(prof.loc[int(c), "avg_final_mrp"]), tol(3))
               for c, v in r["k5_avg_final_mrp"].items()]
    checks += [Check("pricing clustering", "PCA explained %", r["pca_total_explained_pct"],
                     sum(pc["pca_explained"]) * 100, tol(2)),
               Check("pricing clustering", "cluster ids match notebook labels", True, pc["ids_match_notebook"])]
    return checks


# ---------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-models", action="store_true",
                        help="Only rebuild processed data and statistics that don't need model runs.")
    parser.add_argument("--save-models", action="store_true",
                        help="Also pickle the fitted estimators to artifacts/models/ (~240 MB). "
                             "The dashboard never loads them; only result tables are needed.")
    args = parser.parse_args()
    global SAVE_MODELS
    SAVE_MODELS = args.save_models
    start = time.time()

    log("Reading the raw Kaggle data from Data/1_Raw/ ...")
    try:
        data = build_analysis_data(read_raw())
    except DatasetNotFoundError as exc:
        log(f"ERROR: {exc}")
        log("The raw data is not part of the repository. See README -> 'Rebuilding from the raw data'.")
        return 1
    ref = load_reference()

    art.save_processed({
        "amazon": data.amazon, "international": data.international,
        "international_full": data.international_full, "may_2022": data.may_2022,
        "pnl_2021": data.pnl_2021, "product": data.product,
        "received_amount": data.received_amount, "expense_detail": data.expense_detail,
        "warehouse_pricing": data.warehouse_pricing,
    })
    checks = dataset_checks(data)

    if args.skip_models:
        exp1_ml = build_exp1_dataset(data.amazon)
        from src.config import EXP11_SPLITS
        from src.models.cancellation import _between, build_exp11_features, rare_states_from_train
        april = _between(build_exp11_features(data.amazon), EXP11_SPLITS["train"])
        rare = rare_states_from_train(april)
    else:
        model_checks, exp1_ml, april, rare = build_models(data, ref)
        checks += model_checks
        checks += build_segmentation(data, ref)
        checks += build_forecasting(data, ref)
        checks += build_pricing_clustering(data, ref)

    checks += build_statistics(data, exp1_ml, april, rare, ref)

    report = to_frame(checks)
    art.save_bundle("reconciliation", {"report": report},
                    {"built_seconds": round(time.time() - start, 1),
                     "ok": int((report["status"] == "OK").sum()), "total": len(report)})

    log("\n=== RECONCILIATION REPORT (reproduced vs notebook) ===")
    summary = report.groupby("area")["status"].value_counts().unstack(fill_value=0)
    log(summary.to_string())
    diffs = report[report["status"] != "OK"]
    if len(diffs):
        log("\nDifferences:")
        with pd.option_context("display.max_rows", None, "display.width", 200,
                               "display.max_colwidth", 60):
            log(diffs[["area", "check", "notebook", "reproduced"]].to_string(index=False))
    log(f"\n{(report['status'] == 'OK').sum()}/{len(report)} checks match. "
        f"Artifacts in {RESULTS_DIR.relative_to(ROOT)}. Total {time.time() - start:.0f}s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
