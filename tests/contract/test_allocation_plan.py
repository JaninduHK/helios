"""Contract test: allocation_plan.v1, with and without the optional best-effort fields."""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest
from jsonschema import Draft202012Validator, ValidationError

from helios_common.config import repo_root

SCHEMAS = repo_root() / "shared/schemas"


def _load(name: str) -> dict[str, Any]:
    return json.loads((SCHEMAS / name).read_text())


V = Draft202012Validator(_load("allocation_plan.v1.json"))


def test_examples_are_valid() -> None:
    Draft202012Validator.check_schema(V.schema)
    V.validate(_load("examples/allocation_plan.json"))                # as before: no new fields
    new = _load("examples/allocation_plan_insufficient.json")
    V.validate(new)
    assert new["insufficient"] and new["slots"][0]["shortfall_mw"] > 0


def test_broken_best_effort_fields_are_rejected() -> None:
    good = _load("examples/allocation_plan_insufficient.json")
    with pytest.raises(ValidationError):
        V.validate({**good, "insufficient": "yes"})
    bad = copy.deepcopy(good)
    bad["slots"][0]["shortfall_mw"] = -1
    with pytest.raises(ValidationError):
        V.validate(bad)
