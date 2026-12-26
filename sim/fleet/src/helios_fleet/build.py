"""Build the simulated `plants` table. Deterministic: same config and seed, same fleet."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from helios_common.config import repo_root
from helios_common.log import get_logger

FLEET_FILE = Path(__file__).resolve().parents[2] / "fleet.yaml"
log = get_logger("helios_fleet")


def _pick(rng: np.random.Generator, weights: dict[str, float]) -> str:
    names = list(weights)
    p = np.array([float(weights[n]) for n in names])
    return names[int(rng.choice(len(names), p=p / p.sum()))]


def build_fleet(cfg: dict[str, Any]) -> pd.DataFrame:
    """One row per plant. Sizes are drawn evenly on a log scale (more small plants than large)."""
    rng = np.random.default_rng(int(cfg["seed"]))
    rows: list[dict[str, Any]] = []
    for kind in ("ground", "rooftop"):
        lo, hi = cfg[kind]["size_kw"]
        for _ in range(int(cfg[kind]["count"])):
            kw = float(np.round(np.exp(rng.uniform(np.log(lo), np.log(hi))), -1))
            point = _pick(rng, cfg["points"][kind])
            fits = {n: t["weight"] for n, t in cfg["tariffs"].items()
                    if t["type"] == kind and t["kw"][0] <= kw <= t["kw"][1]}
            scheme = _pick(rng, fits)
            battery = kind == "rooftop" and rng.random() < float(cfg["battery_share_rooftop"])
            i = len(rows) + 1
            rows.append({
                "plant_id": f"P{i:04d}", "name": f"Simulated {kind} {i:02d} ({point})",
                "type": kind, "capacity_kw": kw, "tariff_scheme": scheme,
                "tariff_lkr_per_kwh": float(cfg["tariffs"][scheme]["lkr_per_kwh"]),
                "district": point, "feeder": f"{point[:3].upper()}-{int(rng.integers(1, 5))}",
                "weather_point": point, "has_battery": bool(battery), "simulated": True})
    return pd.DataFrame(rows)


def variant(cfg: dict[str, Any], name: str) -> dict[str, Any]:
    """The config with the changes listed under `variants.<name>`."""
    return {**cfg, **{k: {**cfg[k], **v} for k, v in cfg["variants"][name].items()}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=FLEET_FILE)
    ap.add_argument("--out", type=Path, default=repo_root(FLEET_FILE.parent) / "data/derived")
    a = ap.parse_args()
    cfg = yaml.safe_load(a.config.read_text(encoding="utf-8"))
    a.out.mkdir(parents=True, exist_ok=True)
    fleets = {"plants": cfg} | {f"plants_{n}": variant(cfg, n) for n in cfg.get("variants", {})}
    for table, c in fleets.items():
        fleet = build_fleet(c)
        fleet.to_parquet(a.out / f"{table}.parquet", index=False)
        mw = fleet.groupby("type")["capacity_kw"].sum() / 1000
        log.info("%s written: %d plants, %.1f MW, %.0f %% rooftop", table, len(fleet), mw.sum(),
                 100 * mw["rooftop"] / mw.sum())


if __name__ == "__main__":
    main()
