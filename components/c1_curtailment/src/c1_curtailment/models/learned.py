"""Learned forecasters (M5): quantile models that correct a simple reference forecast.

Both models below predict `y - base`, where `base` is the point forecast of another registered
forecaster (config `base`, e.g. the physical PV model for solar, the same-day-type profile for
demand). Why: demand and solar grow over the years and neither a tree nor a small network can
follow growth it has not seen; the base carries the level, the model learns the base's mistakes.

Shared config parameters
  base         name of the reference forecaster (null = predict y directly)
  quantiles    quantiles to fit (must include those asked for later)
  train_days   use only the last N days of training rows (null = all)
  max_rows     random subset of the training rows, for the large intraday frames (null = all)
  exclude      feature name prefixes to leave out (ablations: "wx_" = no weather)
  seed
The operator's plan (`pucsl_plan`) is never a feature: it is a competitor in the comparison.
"""

from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import pandas as pd

from c1_curtailment.models.base import make, qcol, register

CALENDAR = ["weekday", "weekend", "holiday", "poya", "adjacent"]
FEATURES = ["lead_slots", "cs_ghi_norm", "sun_elev", "slot_of_day", "hour_sin", "hour_cos",
            "doy_sin", "doy_cos", *CALENDAR]
FEATURE_PREFIXES = ("y_", "hist_q", "csi_", "wx_")


def feature_frame(X: pd.DataFrame, exclude: tuple[str, ...] = ()) -> pd.DataFrame:
    """Numeric features known at issue time (never `y`, the plan or the scoring-only flags)."""
    cols = [c for c in X.columns if c in FEATURES or c.startswith(FEATURE_PREFIXES)]
    cols = [c for c in cols if not c.startswith(exclude)] if exclude else cols
    return X[cols].astype(float)


class _Residual:
    """Handles the base forecast, row selection, night slots and quantile order."""

    name = "residual"

    def __init__(self, base: str | None = None, quantiles: tuple[float, ...] = (0.1, 0.5, 0.9),
                 train_days: int | None = None, max_rows: int | None = None,
                 exclude: tuple[str, ...] = (), seed: int = 42, **params: Any) -> None:
        self.base, self.quantiles = base, [float(q) for q in quantiles]
        self.train_days, self.max_rows = train_days, max_rows
        self.exclude, self.seed = tuple(exclude), int(seed)
        self.params: dict[str, Any] = {"base": base, "train_days": train_days,
                                       "max_rows": max_rows, "exclude": self.exclude,
                                       "seed": seed, **params}
        self.model_params = params
        self._base: Any = None

    def _offset(self, X: pd.DataFrame) -> pd.Series:
        if self._base is None:
            return pd.Series(0.0, index=X.index)
        return self._base.predict_quantiles(X, [0.5])[qcol(0.5)].fillna(X["y_histavg"])

    @staticmethod
    def _active(X: pd.DataFrame) -> pd.Series:
        """Rows to model: everything for demand, daylight for solar (night is exactly 0)."""
        return (X["target"] != "solar") | (X["cs_ghi_norm"] > 0)

    def fit(self, train: pd.DataFrame) -> None:
        if self.base:
            self._base = make(self.base)
            self._base.fit(train)
        d = train[self._active(train) & train["y"].notna()]
        if self.train_days:
            d = d[d["ts"] > d["ts"].max() - pd.Timedelta(days=int(self.train_days))]
        if self.max_rows and len(d) > self.max_rows:
            d = d.sample(int(self.max_rows), random_state=self.seed)
        r = d["y"] - self._offset(d)
        d, r = d[r.notna()], r[r.notna()]
        F = feature_frame(d, self.exclude)
        self._cols = list(F.columns)
        self._fit(F.to_numpy(), r.to_numpy())

    def predict_quantiles(self, X: pd.DataFrame, quantiles: list[float]) -> pd.DataFrame:
        missing = [q for q in quantiles if q not in self.quantiles]
        if missing:
            raise ValueError(f"{self.name} was fitted for {self.quantiles}, not {missing}; "
                             "set `quantiles` in its params")
        F = feature_frame(X, self.exclude)[self._cols].to_numpy()
        # sorting removes any crossing of separately fitted quantiles (P10 > P50)
        p = np.sort(self._predict(F), axis=1) + self._offset(X).to_numpy()[:, None]
        order = sorted(self.quantiles)
        out = pd.DataFrame({qcol(q): p[:, order.index(q)] for q in quantiles}, index=X.index)
        solar = (X["target"] == "solar").to_numpy()
        out.loc[solar] = out.loc[solar].clip(lower=0)
        out.loc[~self._active(X)] = 0.0
        return out

    def _fit(self, F: np.ndarray, r: np.ndarray) -> None:
        raise NotImplementedError

    def _predict(self, F: np.ndarray) -> np.ndarray:
        """rows x quantiles (ascending)."""
        raise NotImplementedError


@register("gbm_quantile")
class GbmQuantile(_Residual):
    """Gradient-boosted trees, one model per quantile (histogram method, as in LightGBM).

    `model_params` go to scikit-learn's HistGradientBoostingRegressor. Missing values are handled
    by the trees themselves."""

    def _fit(self, F: np.ndarray, r: np.ndarray) -> None:
        from sklearn.ensemble import HistGradientBoostingRegressor

        p = {"max_iter": 300, "learning_rate": 0.05, "max_leaf_nodes": 31,
             "min_samples_leaf": 100, "l2_regularization": 1.0, **self.model_params}
        self._models = [HistGradientBoostingRegressor(
            loss="quantile", quantile=q, early_stopping=False, random_state=self.seed, **p)
            .fit(F, r) for q in sorted(self.quantiles)]

    def _predict(self, F: np.ndarray) -> np.ndarray:
        return np.column_stack([m.predict(F) for m in self._models])


@register("nn_quantile")
class NnQuantile(_Residual):
    """Small neural network trained on the pinball loss of all quantiles at once.

    Two hidden layers; several networks from different random starts are averaged because one
    small network varies from run to run. Needs the optional `neural` packages (torch)."""

    def _fit(self, F: np.ndarray, r: np.ndarray) -> None:
        import torch

        p = {"hidden": 128, "epochs": 20, "batch": 512, "lr": 1e-3, "weight_decay": 1e-3,
             "dropout": 0.1, "members": 3, **self.model_params}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # a column with no values becomes 0
            self._mu, sd = np.nan_to_num(np.nanmean(F, axis=0)), np.nanstd(F, axis=0)
        self._sd = np.where(np.nan_to_num(sd) > 1e-9, sd, 1.0)
        self._r_mu, self._r_sd = float(r.mean()), float(r.std()) or 1.0
        x = torch.tensor(self._scale(F))
        y = torch.tensor(((r - self._r_mu) / self._r_sd).astype(np.float32))[:, None]
        tau = torch.tensor(sorted(self.quantiles), dtype=torch.float32)
        self._nets = []
        for k in range(int(p["members"])):
            torch.manual_seed(self.seed + k)
            h = int(p["hidden"])
            net = torch.nn.Sequential(
                torch.nn.Linear(x.shape[1], h), torch.nn.SiLU(), torch.nn.Dropout(p["dropout"]),
                torch.nn.Linear(h, h), torch.nn.SiLU(), torch.nn.Dropout(p["dropout"]),
                torch.nn.Linear(h, len(tau)))
            opt = torch.optim.AdamW(net.parameters(), lr=p["lr"], weight_decay=p["weight_decay"])
            steps = int(p["epochs"]) * -(-len(x) // int(p["batch"]))
            sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, steps)
            for _ in range(int(p["epochs"])):
                for idx in torch.randperm(len(x)).split(int(p["batch"])):
                    e = y[idx] - net(x[idx])
                    loss = torch.maximum(tau * e, (tau - 1) * e).mean()
                    opt.zero_grad()
                    loss.backward()
                    opt.step()
                    sched.step()
            self._nets.append(net.eval())

    def _scale(self, F: np.ndarray) -> np.ndarray:
        """Standardised, outliers limited to 5 sd, missing = average."""
        z = np.clip((F - self._mu) / self._sd, -5, 5)
        return np.nan_to_num(z).astype(np.float32)

    def _predict(self, F: np.ndarray) -> np.ndarray:
        import torch

        x = torch.tensor(self._scale(F))
        with torch.no_grad():
            z = torch.stack([net(x) for net in self._nets]).mean(dim=0).numpy()
        return z.astype(float) * self._r_sd + self._r_mu
