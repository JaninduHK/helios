"""F3 acceptance (subset needed by C1): config precedence, sim clock speed, slot maths."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from helios_common import clock, config, slots


def test_config_env_wins(tmp_path: Path) -> None:
    f = tmp_path / "project.yaml"
    f.write_text("curtailment:\n  risk_level: 0.9\nname: HELIOS\n")
    cfg = config.load(f, env={"HELIOS__CURTAILMENT__RISK_LEVEL": "0.95", "OTHER": "x"})
    assert cfg["curtailment"]["risk_level"] == 0.95
    assert cfg["name"] == "HELIOS"


def test_repo_project_yaml_loads() -> None:
    assert config.load(env={})["time"]["slot_minutes"] == 15


def test_sim_clock_speed_60_is_one_hour_per_minute() -> None:
    t = [0.0]
    start = datetime(2026, 5, 1, 0, 0, tzinfo=UTC)
    c = clock.Clock("sim", start, 60.0, monotonic=lambda: t[0])
    t[0] = 60.0
    assert c.now() == start + timedelta(hours=1)


def test_clock_from_env_sim() -> None:
    c = clock.from_env({"HELIOS_CLOCK": "sim", "HELIOS_SIM_START": "2026-05-01T00:00:00Z"})
    assert c.mode == "sim" and c.now() >= datetime(2026, 5, 1, tzinfo=UTC)


def test_real_clock_is_aware_utc() -> None:
    assert clock.Clock().now().tzinfo is UTC


def test_slot_start_and_end() -> None:
    t = datetime(2026, 5, 1, 6, 44, 59, tzinfo=UTC)
    assert slots.slot_start(t) == datetime(2026, 5, 1, 6, 30, tzinfo=UTC)
    assert slots.slot_end(t) == datetime(2026, 5, 1, 6, 45, tzinfo=UTC)


def test_naive_rejected() -> None:
    with pytest.raises(ValueError):
        slots.slot_start(datetime(2026, 5, 1))  # noqa: DTZ001


def test_colombo_day_is_96_slots_starting_1830_utc() -> None:
    start, end = slots.local_day_bounds(date(2026, 5, 1))
    assert start == datetime(2026, 4, 30, 18, 30, tzinfo=UTC)
    assert len(list(slots.slot_range(start, end))) == 96


def test_local_roundtrip() -> None:
    local = datetime(2026, 5, 1, 12, 0)  # noqa: DTZ001 - naive means Colombo local
    u = slots.to_utc(local)
    assert u == datetime(2026, 5, 1, 6, 30, tzinfo=UTC)
    assert slots.to_local(u).replace(tzinfo=None) == local
