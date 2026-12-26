"""Load project.yaml plus environment overrides (env wins).

Env overrides use HELIOS__ prefix and double underscores for nesting, e.g.
``HELIOS__CURTAILMENT__RISK_LEVEL=0.95`` overrides ``curtailment.risk_level``.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

ENV_PREFIX = "HELIOS__"


def repo_root(start: Path | None = None) -> Path:
    """Walk up from ``start`` until a folder containing project.yaml is found."""
    here = (start or Path(__file__)).resolve()
    for p in [here, *here.parents]:
        if (p / "project.yaml").is_file():
            return p
    raise FileNotFoundError("project.yaml not found above " + str(here))


def _coerce(value: str) -> Any:
    """Parse an env string as YAML so numbers and booleans keep their type."""
    return yaml.safe_load(value)


def load(path: Path | None = None, env: dict[str, str] | None = None) -> dict[str, Any]:
    """Return project settings: file values, then env overrides on top."""
    path = path or repo_root() / "project.yaml"
    with open(path, encoding="utf-8") as f:
        cfg: dict[str, Any] = yaml.safe_load(f) or {}
    for key, raw in (os.environ if env is None else env).items():
        if not key.startswith(ENV_PREFIX):
            continue
        parts = key[len(ENV_PREFIX):].lower().split("__")
        node = cfg
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = _coerce(raw)
    return cfg
