"""Pretrained time-series model Chronos-2 (arXiv 2510.15821), used as it is, without training.

It reads the last `context_days` of the series together with weather and calendar series that are
also known for the forecast period, and returns quantiles directly. `fit` does nothing.

Context comes from `issue.History`, which only hands out what was known at the issue time.
Needs the optional `neural` packages; the weights (about 0.5 GB) are downloaded from Hugging Face
once, at the fixed `revision`, so results do not change if the authors update the model.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

from c1_curtailment.issue import SLOT, History
from c1_curtailment.models.base import qcol, register

COVARIATES = ("cs_ghi_norm", "weekend", "holiday", "poya", "wx_shortwave_radiation",
              "wx_temperature_2m", "wx_cloud_cover")


@lru_cache(maxsize=1)
def _pipeline(model: str, revision: str | None, device: str) -> Any:
    from chronos import Chronos2Pipeline

    return Chronos2Pipeline.from_pretrained(model, revision=revision, device_map=device)


@register("chronos2")
class Chronos2:
    def __init__(self, model: str = "autogluon/chronos-2", revision: str | None = None,
                 device: str = "cpu", context_days: int = 42,
                 covariates: tuple[str, ...] = COVARIATES, batch_size: int = 256) -> None:
        self.params: dict[str, Any] = {
            "model": model, "revision": revision, "device": device, "context_days": context_days,
            "covariates": tuple(covariates), "batch_size": batch_size}
        self._history: History | None = None

    def use_history(self, history: History) -> None:
        self._history = history

    def fit(self, train: pd.DataFrame) -> None:
        return None

    def predict_quantiles(self, X: pd.DataFrame, quantiles: list[float]) -> pd.DataFrame:
        h = self._history
        if h is None:
            raise RuntimeError("chronos2 needs the past series: call use_history first")
        p = self.params
        # forecasts depend only on the issue time, so overlapping windows reuse them
        cache = h.cache.setdefault(str((self.name, p, quantiles)), {})
        last = X.groupby("issue_time")["ts"].max()
        todo: dict[int, list[tuple[pd.Timestamp, dict[str, Any]]]] = {}
        for it, end in last.items():
            if (it, end) in cache:
                continue
            w = h.window(it, end, int(p["context_days"]) * 96)
            n = int((w.index <= it - SLOT).sum())
            # a column without any known value (e.g. weather variable not loaded) is left out
            cov = {c: w[c].to_numpy(np.float32) for c in p["covariates"]
                   if c in w and w[c].notna().any()}
            todo.setdefault(len(w) - n, []).append((it, {
                "target": w["y"].to_numpy(np.float32)[:n],
                "past_covariates": {c: v[:n] for c, v in cov.items()},
                "future_covariates": {c: v[n:] for c, v in cov.items()}}))
        for steps, items in todo.items():
            pipe = _pipeline(p["model"], p["revision"], p["device"])
            q, _ = pipe.predict_quantiles([x for _, x in items], prediction_length=steps,
                                          quantile_levels=quantiles, batch_size=p["batch_size"])
            for (it, _), a in zip(items, q, strict=True):
                cache[(it, last[it])] = pd.DataFrame(
                    np.sort(a[0].float().numpy(), axis=1), columns=[qcol(v) for v in quantiles],
                    index=pd.date_range(it, periods=steps, freq=SLOT))
        out = pd.DataFrame(np.nan, index=X.index, columns=[qcol(v) for v in quantiles])
        for it, g in X.groupby("issue_time"):
            out.loc[g.index] = cache[(it, last[it])].reindex(
                pd.DatetimeIndex(g["ts"])).to_numpy()
        solar = X["target"] == "solar"
        out.loc[solar] = out.loc[solar].clip(lower=0)
        out.loc[solar & (X["cs_ghi_norm"] <= 0)] = 0.0
        return out
