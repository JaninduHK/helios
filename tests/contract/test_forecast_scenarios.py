"""Contract test: the forecast_scenarios.v1 example matches its schema; broken messages do not."""

from __future__ import annotations

import json
from typing import Any

import pytest
from jsonschema import Draft202012Validator, ValidationError

from helios_common.config import repo_root

SCHEMAS = repo_root() / "shared/schemas"


def _load(name: str) -> dict[str, Any]:
    return json.loads((SCHEMAS / name).read_text())


def test_example_is_valid() -> None:
    schema = _load("forecast_scenarios.v1.json")
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(_load("examples/forecast_scenarios.json"))


@pytest.mark.parametrize("change", [{"v": 2}, {"paths": []}, {"target": "wind"}, {"extra": 1}])
def test_broken_messages_are_rejected(change: dict[str, Any]) -> None:
    v = Draft202012Validator(_load("forecast_scenarios.v1.json"))
    with pytest.raises(ValidationError):
        v.validate({**_load("examples/forecast_scenarios.json"), **change})
