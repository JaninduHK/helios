"""From three quantiles to a full distribution (used for CRPS and surplus scenarios).

Forecasters give P10 / P50 / P90 only. To score the whole distribution (CRPS) and to draw
scenarios we need values between and beyond them. We use a **split normal**: a normal curve
centred on P50 whose spread below P50 is set by P10 and above P50 by P90:

    sigma_lo = (P50 - P10) / 1.2816      sigma_hi = (P90 - P50) / 1.2816
    Q(tau)   = P50 + sigma_lo · z(tau)   if tau < 0.5,   P50 + sigma_hi · z(tau)   otherwise

It reproduces the three quantiles exactly, allows skew (solar errors are skewed), and has thin
normal tails beyond P10/P90. Solar is then censored at 0 (a forecast can't be below zero).
This is an assumption about the tails; it is stated in the report.
"""

from __future__ import annotations

import numpy as np
from scipy.stats import norm

Z90 = float(norm.ppf(0.9))


def spreads(p10: np.ndarray, p50: np.ndarray, p90: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    lo = np.maximum(np.asarray(p50) - np.asarray(p10), 0.0) / Z90
    hi = np.maximum(np.asarray(p90) - np.asarray(p50), 0.0) / Z90
    return lo, hi


def from_z(z: np.ndarray, p50: np.ndarray, s_lo: np.ndarray, s_hi: np.ndarray,
           lower: float | None = None) -> np.ndarray:
    """Values at standard-normal scores z (shape rows x k) for each row's split normal."""
    x = p50[:, None] + np.where(z < 0, s_lo[:, None], s_hi[:, None]) * z
    return np.maximum(x, lower) if lower is not None else x


def crps(y: np.ndarray, p10: np.ndarray, p50: np.ndarray, p90: np.ndarray,
         lower: float | None = None, n_tau: int = 99) -> np.ndarray:
    """CRPS per row = 2 x mean pinball loss over a fine quantile grid of the split normal."""
    tau = np.arange(1, n_tau + 1) / (n_tau + 1)
    s_lo, s_hi = spreads(p10, p50, p90)
    q = from_z(np.broadcast_to(norm.ppf(tau), (len(y), n_tau)), np.asarray(p50), s_lo, s_hi,
               lower)
    d = np.asarray(y)[:, None] - q
    return 2 * np.maximum(tau * d, (tau - 1) * d).mean(axis=1)
