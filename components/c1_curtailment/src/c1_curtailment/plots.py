"""Figures for M0: one week of generation by source plus total demand (local time on the axis)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ORDER = ["solar_rooftop", "solar_ground", "wind", "hydro_major", "hydro_mini", "biomass",
         "coal", "oil", "bess", "other"]
COLORS = {"solar_rooftop": "#f6b400", "solar_ground": "#e07b00", "wind": "#58a4b0",
          "hydro_major": "#1f5f99", "hydro_mini": "#6aa0d6", "biomass": "#6b8e23",
          "coal": "#444444", "oil": "#8c564b", "bess": "#9467bd", "other": "#bbbbbb"}


def week_plot(wide: pd.DataFrame, start: str, days: int, title: str, path: Path,
              shade: list[tuple[str, str, str]] | None = None) -> Path:
    """Stacked generation by group, total demand and grid demand (total - rooftop) lines.

    start is a local date; shade is a list of (local_start_date, local_end_date, label).
    """
    t0 = pd.Timestamp(start, tz="Asia/Colombo")
    w = wide.copy()
    w.index = w.index.tz_convert("Asia/Colombo")
    w = w[(w.index >= t0) & (w.index < t0 + pd.Timedelta(days=days))]
    cols = [c for c in ORDER if c in w.columns]
    pos = w[cols].clip(lower=0).fillna(0)
    fig, ax = plt.subplots(figsize=(13, 5))
    ax.stackplot(pos.index, *[pos[c] for c in cols], labels=cols,
                 colors=[COLORS[c] for c in cols], alpha=0.85, linewidth=0)
    total = w[cols].sum(axis=1, min_count=1)
    ax.plot(total.index, total, color="black", lw=1.4, label="total demand (sum of sources)")
    if "solar_rooftop" in w.columns and w["solar_rooftop"].notna().any():
        grid = total - w["solar_rooftop"].fillna(0)
        ax.plot(grid.index, grid, color="black", lw=1, ls="--",
                label="grid demand (total - rooftop)")
    for s, e, label in shade or []:
        a = pd.Timestamp(s, tz="Asia/Colombo")
        b = pd.Timestamp(e, tz="Asia/Colombo") + pd.Timedelta(days=1)
        ax.axvspan(a, b, color="red", alpha=0.08)
        ax.text(a, ax.get_ylim()[1] * 0.97, " " + label, color="darkred", va="top", fontsize=9)
    ax.set_title(title)
    ax.set_ylabel("MW")
    ax.set_xlabel("Sri Lanka local time")
    ax.legend(loc="upper left", fontsize=8, ncol=4)
    ax.margins(x=0)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path
