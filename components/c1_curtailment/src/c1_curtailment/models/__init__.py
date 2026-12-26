"""Forecasters. Importing this package registers all built-in methods (heavy packages such as
torch are only imported when a method that needs them is used)."""

from c1_curtailment.models import baselines as _baselines  # noqa: F401  (registers)
from c1_curtailment.models import learned as _learned  # noqa: F401
from c1_curtailment.models import pretrained as _pretrained  # noqa: F401
from c1_curtailment.models.base import REGISTRY, Forecaster, make, register

__all__ = ["REGISTRY", "Forecaster", "make", "register"]
