"""C1 settings: component config file + data folder resolution."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from helios_common.config import repo_root

COMPONENT_DIR = Path(__file__).resolve().parents[2]
CONFIG_FILE = COMPONENT_DIR / "config" / "c1.yaml"
OUT_DIR = COMPONENT_DIR / "eval" / "out"


@lru_cache
def load() -> dict[str, Any]:
    with open(CONFIG_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _resolve(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else repo_root(COMPONENT_DIR) / p


def derived_dir() -> Path:
    """Ingest tables: env HELIOS_DERIVED_DIR, else c1.yaml derived_dir."""
    return _resolve(os.environ.get("HELIOS_DERIVED_DIR") or load()["derived_dir"])


def data_dir() -> Path:
    """Data root: env HELIOS_DATA_DIR, else c1.yaml data_dir relative to the repo root."""
    return _resolve(os.environ.get("HELIOS_DATA_DIR") or load()["data_dir"])
