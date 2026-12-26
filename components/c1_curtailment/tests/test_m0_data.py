"""M0: raw loaders, quality checks and calendar flags on small synthetic files (offline)."""

from pathlib import Path

import pandas as pd
import pytest

from c1_curtailment import quality
from c1_curtailment.data import raw

GROUPS = {"Solar": "solar_ground", "Coal": "coal", "BESS": "bess"}


def _write_day(folder: Path, day: str, rows: list[tuple[str, int, float | None]]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=["timestamp_utc", "plant_id", "mw"]).to_csv(folder / f"{day}.csv",
                                                                           index=False)


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    pd.DataFrame({"plant_id": [1, 2, 3], "plant_name": ["S", "C", "B"],
                  "energy_type": ["Solar", "Coal", "BESS"], "capacity_data": ["100", "50", "0"]}
                 ).to_csv(tmp_path / "plants.csv", index=False)
    # Local day 2026-05-01 = 2026-04-30T18:30Z .. 2026-05-01T18:15Z (96 slots)
    slots = pd.date_range("2026-04-30T18:30Z", periods=96, freq="15min")
    rows: list[tuple[str, int, float | None]] = []
    for i, t in enumerate(slots):
        s = t.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        if i == 10:          # one slot with no values at all -> missing slot
            rows += [(s, 1, None), (s, 2, None), (s, 3, None)]
            continue
        rows += [(s, 1, 120.0 if i == 40 else 5.0), (s, 2, -2.0 if i == 0 else 40.0), (s, 3, -10.0)]
    _write_day(tmp_path / "raw" / "actual", "2026-05-01", rows)
    return tmp_path


def test_load_dispatch_is_utc_and_keeps_empty_cells(data_dir: Path) -> None:
    long = raw.load_dispatch(data_dir)
    assert str(long["ts"].dt.tz) == "UTC"
    assert long["mw"].isna().sum() == 3
    assert len(long) == 96 * 3


def test_missing_slots_counted(data_dir: Path) -> None:
    m = quality.missing_by_month(raw.load_dispatch(data_dir))
    assert m.loc["2026-05", "expected"] == 96
    assert m.loc["2026-05", "missing"] == 1
    assert m.loc["2026-05", "empty_cells"] == 3
    assert quality.partial_days(raw.load_dispatch(data_dir))["slots_with_values"].tolist() == [95]


def test_duplicates_detected(data_dir: Path) -> None:
    long = raw.load_dispatch(data_dir)
    assert quality.duplicates(long) == 0
    assert quality.duplicates(pd.concat([long, long.head(2)])) == 2


def test_negatives_and_over_capacity(data_dir: Path) -> None:
    plants = raw.load_plants(data_dir)
    cov = quality.plant_coverage(raw.load_dispatch(data_dir), plants).set_index("plant_id")
    assert cov.loc[2, "negatives"] == 1
    assert cov.loc[3, "negatives"] == 0            # BESS may be negative (charging)
    assert cov.loc[1, "above_capacity"] == 1       # 120 MW > 105 % of 100


def test_wide_by_group_and_night_solar(data_dir: Path) -> None:
    long = raw.add_source_group(raw.load_dispatch(data_dir), raw.load_plants(data_dir), GROUPS)
    wide = raw.wide_by_group(long)
    assert set(wide.columns) == {"solar_ground", "coal", "bess"}
    night = quality.solar_at_night(wide).set_index("group")
    assert night.loc["solar_ground", "slots"] > 0  # 5 MW reported at local midnight


def test_weather_forecast_columns_renamed_and_utc(tmp_path: Path) -> None:
    (tmp_path / "weather").mkdir()
    pd.DataFrame({"time_lk": ["2026-05-01T12:00"], "cloud_cover": [10],
                  "cloud_cover_previous_day1": [20]}).to_csv(
        tmp_path / "weather" / "forecast_colombo.csv", index=False)
    w = raw.load_weather(tmp_path, "forecast")
    assert list(w.columns) == ["ts", "point", "cloud_cover_day0", "cloud_cover_day1"]
    assert w.loc[0, "ts"] == pd.Timestamp("2026-05-01T07:00Z")  # label + 30 min


def test_tables_reader_refuses_tables_c1_does_not_consume() -> None:
    from c1_curtailment.data import tables

    with pytest.raises(ValueError):
        tables.read("allocations")
