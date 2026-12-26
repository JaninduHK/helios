"""The Forecaster interface and registry (spec `models`).

Methods are chosen by name in an experiment config, never wired into code. A new method is one
class decorated with @register("name") plus a config entry.

Data contract: `train` and `X` are issue frames (`c1_curtailment.issue.build`): one row per
(issue_time, ts) with features known at issue time; `train` also has `y`. `predict_quantiles`
returns one column per quantile, named like "q0.1", aligned to X's index.

A method that needs the past series itself (not only lag features) may define
`use_history(history: issue.History)`; the backtest calls it before `fit`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol, runtime_checkable

import pandas as pd


@runtime_checkable
class Forecaster(Protocol):
    name: str
    params: dict[str, Any]

    def fit(self, train: pd.DataFrame) -> None: ...

    def predict_quantiles(self, X: pd.DataFrame, quantiles: list[float]) -> pd.DataFrame: ...


REGISTRY: dict[str, Callable[..., Forecaster]] = {}


def register(name: str) -> Callable[[type], type]:
    def deco(cls: type) -> type:
        if name in REGISTRY:
            raise ValueError(f"forecaster {name!r} already registered")
        cls.name = name  # type: ignore[attr-defined]
        REGISTRY[name] = cls
        return cls
    return deco


def make(name: str, **params: Any) -> Forecaster:
    if name not in REGISTRY:
        raise KeyError(f"unknown forecaster {name!r}; registered: {sorted(REGISTRY)}")
    return REGISTRY[name](**params)


def qcol(q: float) -> str:
    return f"q{q:g}"
