"""Rule-based, data-derived insight statements.

Each rule computes its numbers from the slice it is given and returns
nothing when the slice is too small to support the statement. There is no
hard-coded finding and no text generation model: the wording is a template,
the numbers are the data. Every insight carries a ``method`` string that the
UI shows on demand, so a reader can check how it was calculated.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.analysis import amazon as am
from src.analysis.inference import two_proportion_ztest
from src.utils.formatting import fmt_inr, fmt_pct

MIN_ORDERS = 300          # minimum orders in a slice before any insight is made
MIN_GROUP_ORDERS = 200    # minimum orders per group for rate comparisons


@dataclass(frozen=True)
class Insight:
    title: str
    body: str
    tone: str          # "positive" | "negative" | "neutral"
    method: str
    icon: str = ":material/insights:"


def _pct(x: float, d: int = 1) -> str:
    return fmt_pct(x * 100, d)


def _orders(df: pd.DataFrame) -> int:
    return am.kpis(df)["orders"]


def amazon_insights(df: pd.DataFrame, current: dict, period: am.Period,
                    cmp: am.Comparison | None = None) -> list[Insight]:
    """Up to eight insights about the filtered Amazon slice."""
    if current["orders"] < MIN_ORDERS:
        return []
    out: list[Insight] = []

    # 1. Period-over-period change in net value
    if cmp and not np.isnan(cmp.changes["net_value"]):
        change = cmp.changes["net_value"]
        before = cmp.previous["net_value"] / cmp.previous_days
        out.append(Insight(
            f"Net order value per day {'up' if change >= 0 else 'down'} {_pct(abs(change))}",
            f"{fmt_inr(before * (1 + change))} a day in {period.label()} vs {fmt_inr(before)} a day in "
            f"{cmp.period.label()}. Orders per day changed by {cmp.changes['orders'] * 100:+.1f}% and "
            f"average order value by {cmp.changes['aov'] * 100:+.1f}%.",
            "positive" if change >= 0 else "negative",
            "Daily averages over full days, under the same non-date filters. A calendar month is "
            "compared with the month before; any other range with the equal-length range before it.",
            ":material/trending_up:" if change >= 0 else ":material/trending_down:"))

    # 2. Value leakage from cancellations and returns
    if current["gross_value"]:
        lost = current["gross_value"] - current["net_value"]
        cancelled = df[df["is_cancelled"]]
        blank = cancelled["amount"].isna().mean() if len(cancelled) else np.nan
        returns = ("" if np.isnan(current["return_rate"]) else
                   f" and {_pct(current['return_rate'])} of tracked shipments are returned")
        out.append(Insight(
            f"At least {_pct(current['value_lost_pct'])} of gross value is lost to cancellations & returns",
            f"{fmt_inr(lost)} of {fmt_inr(current['gross_value'])} recorded order value is on "
            f"cancelled, returned or lost lines. {_pct(current['cancel_rate'])} of orders are cancelled"
            f"{returns}.",
            "negative" if current["value_lost_pct"] > 0.1 else "neutral",
            "Gross = sum of Amount on all lines; net = sum on lines not Cancelled, Returned or "
            f"Lost / damaged. A lower bound: {_pct(blank)} of cancelled lines have no Amount, and returns "
            "are only recorded for Merchant-fulfilled orders.",
            ":material/money_off:"))

    # 3. Category concentration
    cat = am.metrics_by(df, "category").sort_values("net_value", ascending=False)
    if len(cat) >= 4 and cat["net_value"].sum() > 0:
        top2 = cat.head(2)
        share = top2["net_value"].sum() / cat["net_value"].sum()
        out.append(Insight(
            f"{top2.iloc[0]['category']} and {top2.iloc[1]['category']} drive {_pct(share)} of net value",
            f"{top2.iloc[0]['category']}: {fmt_inr(top2.iloc[0]['net_value'])} · "
            f"{top2.iloc[1]['category']}: {fmt_inr(top2.iloc[1]['net_value'])}. "
            f"The remaining {len(cat) - 2} categories share {_pct(1 - share)}.",
            "neutral",
            "Net order value by product category (line level).",
            ":material/category:"))

    # 4. Fulfilment cancellation gap with a significance test
    ful = am.metrics_by(df, "fulfilment").set_index("fulfilment")
    if {"Amazon", "Merchant"} <= set(ful.index) and ful["orders"].min() >= MIN_GROUP_ORDERS:
        m, a = ful.loc["Merchant"], ful.loc["Amazon"]
        test = two_proportion_ztest(m["cancelled_orders"], m["orders"], a["cancelled_orders"], a["orders"])
        sig = test["p_value"] < 0.05
        p_txt = "< 0.001" if test["p_value"] < 0.001 else f"= {test['p_value']:.3f}"
        out.append(Insight(
            f"Merchant-fulfilled orders cancel at {_pct(m['cancel_rate'])} vs {_pct(a['cancel_rate'])}",
            f"A gap of {abs(test['diff']) * 100:.1f} percentage points between Merchant- and "
            f"Amazon-fulfilled orders, which is "
            f"{'statistically significant' if sig else 'not statistically significant'} "
            f"(two-proportion z-test, p {p_txt}). Significance is not size: see the effect size "
            "of the χ² test on the Orders & Cancellations page.",
            "negative" if sig and test["diff"] > 0 else "neutral",
            "Order-level cancellation rate per fulfilment type; pooled two-proportion z-test, "
            "α = 0.05. Association, not causation.",
            ":material/local_shipping:"))

    # 5. Geographic concentration
    geo = am.metrics_by(df, "state").sort_values("net_value", ascending=False)
    geo = geo[~geo["state"].isin(["Unknown", "APO (Army Post Office)"])]
    if len(geo) >= 10 and geo["net_value"].sum() > 0:
        top5 = geo.head(5)["net_value"].sum() / geo["net_value"].sum()
        lead = geo.iloc[0]
        out.append(Insight(
            f"Top 5 states generate {_pct(top5)} of net value",
            f"{lead['state']} leads with {_pct(lead['net_value'] / geo['net_value'].sum())} "
            f"({fmt_inr(lead['net_value'])}), followed by "
            f"{', '.join(geo['state'].iloc[1:5])}. Orders shipped to {len(geo)} states and union territories.",
            "neutral",
            "Net order value by normalised shipping state (spelling variants merged).",
            ":material/map:"))

    # 6. Promotions, within Amazon-fulfilled retained orders only. Almost every
    #    shipped Merchant order carries a promotion id and almost no cancelled
    #    line does, so a wider comparison would measure fulfilment or recording.
    base = df[df["is_retained"] & df["fulfilment"].eq("Amazon")]
    promo = am.metrics_by(base, "promotion").set_index("promotion")
    if {"With promotion", "No promotion"} <= set(promo.index) and promo["orders"].min() >= MIN_GROUP_ORDERS:
        w, n = promo.loc["With promotion"], promo.loc["No promotion"]
        out.append(Insight(
            f"{_pct(w['orders'] / _orders(base))} of Amazon-fulfilled orders carry a promotion",
            f"Their average order value is {fmt_inr(w['aov'], compact=False)} vs "
            f"{fmt_inr(n['aov'], compact=False)} without a promotion "
            f"({am.pct_change(w['aov'], n['aov']) * 100:+.1f}%).",
            "neutral",
            "Amazon-fulfilled orders not cancelled, grouped by promotion id. Merchant-fulfilled orders are "
            "left out because nearly all of them carry an id. Descriptive only: promotions were not "
            "randomly assigned and product mix differs.",
            ":material/sell:"))

    # 7. Return hotspot by category
    ret = am.metrics_by(df, "category", ci=True)
    ret = ret[ret["tracked_orders"] >= MIN_GROUP_ORDERS].sort_values("return_rate", ascending=False)
    if len(ret) >= 3:
        top = ret.iloc[0]
        stands_out = top["return_ci_low"] > current["return_rate"]
        out.append(Insight(
            f"{top['category']} is returned more than average: {_pct(top['return_rate'])}" if stands_out else
            f"No category is clearly returned more than the {_pct(current['return_rate'])} average",
            ("" if stands_out else f"{top['category']} is highest at {_pct(top['return_rate'])}, but that is "
             "within the margin of error. ") +
            f"95% CI {_pct(top['return_ci_low'])}–{_pct(top['return_ci_high'])} on "
            f"{int(top['tracked_orders']):,} tracked orders, vs {_pct(current['return_rate'])} overall. "
            f"Lowest: {ret.iloc[-1]['category']} ({_pct(ret.iloc[-1]['return_rate'])}).",
            "negative" if stands_out else "neutral",
            f"Returned ÷ tracked orders, for categories with ≥ {MIN_GROUP_ORDERS} tracked orders; Wilson "
            "95% confidence interval. Only Merchant-fulfilled orders are tracked.",
            ":material/assignment_return:"))

    # 8. SKU concentration
    curve = am.concentration_curve(df, "sku")
    if len(curve) >= 50:
        n, frac = am.items_for_share(curve, 0.8)
        out.append(Insight(
            f"{_pct(frac)} of SKUs generate 80% of net value",
            f"{n:,} of {len(curve):,} SKUs with net sales. A long tail of "
            f"{len(curve) - n:,} SKUs makes up the remaining 20%.",
            "neutral",
            "SKUs ranked by net order value; cumulative share (Pareto).",
            ":material/stacked_bar_chart:"))
    return out
