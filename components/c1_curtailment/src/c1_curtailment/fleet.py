"""Plants C1 can limit: read the `plants` table and split national solar over them (spec: `fleet`).

The table is the real register when it exists, otherwise the simulated one from `make fleet`.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from c1_curtailment.data import tables


def load(table: str = "plants") -> pd.DataFrame:
    """`table`: the register, or another simulated fleet (`plants_rooftop_heavy`)."""
    p = tables.read(table).sort_values("plant_id").reset_index(drop=True)
    p["cap_mw"] = p["capacity_kw"] / 1000.0
    return p


def plant_output(total_mw: np.ndarray, ghi: pd.DataFrame, plants: pd.DataFrame) -> np.ndarray:
    """Split the fleet's output per slot over plants by rated power x irradiance at their point.

    `total_mw` is one value per slot, or slots x scenarios; the result has plants on axis 1.
    `ghi` has one column per weather point. No plant goes above its rated power; the sum is kept."""
    cap = plants["cap_mw"].to_numpy()
    w = ghi[list(plants["weather_point"])].fillna(0.0).clip(lower=0).to_numpy(copy=True)
    dark = w.sum(axis=1) <= 0
    w[dark] = 1.0                           # first and last light: no pattern, split by rated power
    total = np.asarray(total_mw, dtype=float)
    out = np.zeros((len(total), len(cap), *total.shape[1:]))
    for t in range(len(total)):
        # output_p = min(cap_p, x * w_p * cap_p); their sum grows with x, so look x up
        x = np.unique(np.r_[0.0, 1.0 / w[t][w[t] > 0]])
        reach = np.minimum(1.0, np.outer(x, w[t])) @ cap
        factor = np.interp(total[t], reach, x)
        out[t] = (cap * np.minimum(1.0, np.multiply.outer(factor, w[t]))).T
    return out
