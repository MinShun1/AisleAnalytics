"""Small, dependency-free inference helpers for rates shown in the dashboard.

Kept in pure Python/numpy so the app does not need SciPy at runtime.
"""
from __future__ import annotations

import math

import numpy as np

Z_95 = 1.959963984540054


def wilson_interval(successes, trials, z: float = Z_95):
    """Wilson score interval for a binomial proportion (vectorised).

    Returns ``(low, high)`` as fractions in [0, 1]; NaN where trials == 0.
    Preferred over the normal approximation because it behaves well for
    small samples and rates near 0 or 1.
    """
    k = np.asarray(successes, dtype=float)
    n = np.asarray(trials, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = k / n
        denom = 1 + z**2 / n
        centre = (p + z**2 / (2 * n)) / denom
        half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
        low, high = centre - half, centre + half
    low = np.where(k == 0, 0.0, low)        # exact bounds (avoid 1e-17 float residue)
    high = np.where(k == n, 1.0, high)
    low = np.where(n > 0, np.clip(low, 0, 1), np.nan)
    high = np.where(n > 0, np.clip(high, 0, 1), np.nan)
    return low, high


def two_proportion_ztest(k1: float, n1: float, k2: float, n2: float) -> dict[str, float]:
    """Two-sided pooled z-test for p1 == p2.

    Returns the difference (p1 - p2), z and p-value. With large n this is
    equivalent to a 2x2 chi-square test without continuity correction.
    """
    if min(n1, n2) <= 0:
        return {"diff": math.nan, "z": math.nan, "p_value": math.nan}
    p1, p2 = k1 / n1, k2 / n2
    pooled = (k1 + k2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    if se == 0:
        return {"diff": p1 - p2, "z": math.nan, "p_value": math.nan}
    z = (p1 - p2) / se
    p_value = math.erfc(abs(z) / math.sqrt(2))
    return {"diff": p1 - p2, "z": z, "p_value": p_value}
