"""P1 acceptance: idempotent build, offline sample, polite downloads (fake network)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
import requests

from helios_ingest import build, calendar, http, pucsl, store, weather

SAMPLE = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "sample_14d"
EVENTS = [{"id": "vesak_2026", "start": "2026-05-01", "end": "2026-05-02", "outage": False,
           "curtailment": True}]


def _build(out: Path) -> dict[str, Any]:
    return build.build_all(SAMPLE, out, date(2026, 4, 1), date(2026, 5, 31), EVENTS)


def test_sample_builds_all_tables_offline(tmp_path: Path) -> None:
    r = _build(tmp_path)["tables"]
    assert r["dispatch[actual]"]["local_days"] == 14
    assert r["dispatch[actual]"]["missing_slots"] == 0
    for t in store.KEYS:
        assert store.table_path(tmp_path, t).exists()
    assert (tmp_path / "ingest_report.json").exists()


def test_rerun_does_not_duplicate_rows(tmp_path: Path) -> None:
    _build(tmp_path)
    first = {t: len(store.read(tmp_path, t)) for t in store.KEYS}
    _build(tmp_path)
    assert {t: len(store.read(tmp_path, t)) for t in store.KEYS} == first
    for t, key in store.KEYS.items():
        assert not store.read(tmp_path, t).duplicated(key).any(), t


def test_dispatch_table_columns_and_utc(tmp_path: Path) -> None:
    _build(tmp_path)
    d = store.read(tmp_path, "dispatch")
    assert list(d.columns) == ["ts", "kind", "plant_id", "plant_or_source", "energy_type", "mw"]
    assert str(d["ts"].dt.tz) == "UTC"
    assert d["ts"].min() == pd.Timestamp("2026-04-23T18:30Z")  # 24 Apr 00:00 local


def test_weather_forecast_one_row_per_lead(tmp_path: Path) -> None:
    _build(tmp_path)
    f = store.read(tmp_path, "weather_forecast")
    assert set(f["issue_lead"]) == {"day0", "day1"}
    assert len(f) == 2 * 14 * 24 * 8


def test_upsert_replaces_on_key(tmp_path: Path) -> None:
    a = pd.DataFrame({"date": [date(2026, 1, 1), date(2026, 1, 2)], "v": [1, 2]})
    store.upsert(a, tmp_path, "calendar")
    n = store.upsert(pd.DataFrame({"date": [date(2026, 1, 2)], "v": [9]}), tmp_path, "calendar")
    out = store.read(tmp_path, "calendar")
    assert n == 2 and out["v"].tolist() == [1, 9]


# ---------------------------------------------------------------- downloads (no network)
class FakeFetch:
    def __init__(self, payload: Any) -> None:
        self.payload, self.calls = payload, []  # type: list[tuple[str, Any]]

    def __call__(self, url: str, params: Any) -> Any:
        self.calls.append((url, params))
        return self.payload(url, params) if callable(self.payload) else self.payload


def test_dispatch_download_skips_saved_days_and_uses_local_day(tmp_path: Path) -> None:
    fetch = FakeFetch({"data": [{"reportTimestamp": "2026-04-30T18:30:00.000Z",
                                 "powerPlantId": 1, "dispatchValueInMW": 5}]})
    got = pucsl.download_dispatch(tmp_path, "actual", date(2026, 5, 1), date(2026, 5, 2),
                                  fetch=fetch, sleep=lambda s: None)
    assert got == [date(2026, 5, 1), date(2026, 5, 2)]
    assert fetch.calls[0][1]["from"] == "2026-04-30T18:30:00.000Z"
    assert fetch.calls[0][1]["to"] == "2026-05-01T18:29:00.000Z"
    again = pucsl.download_dispatch(tmp_path, "actual", date(2026, 5, 1), date(2026, 5, 2),
                                    fetch=fetch, sleep=lambda s: None)
    assert again == [] and len(fetch.calls) == 2


def test_refetch_incomplete_days(tmp_path: Path) -> None:
    fetch = FakeFetch({"data": []})
    pucsl.download_dispatch(tmp_path, "dayahead", date(2026, 5, 1), date(2026, 5, 1),
                            fetch=fetch, sleep=lambda s: None)
    assert pucsl.days_without_values(tmp_path, "dayahead") == ["2026-05-01"]
    got = pucsl.download_dispatch(tmp_path, "dayahead", date(2026, 5, 1), date(2026, 5, 1),
                                  refetch_incomplete=True, fetch=fetch, sleep=lambda s: None)
    assert got == [date(2026, 5, 1)]


def _meteo(url: str, p: Any) -> Any:
    """Fake Open-Meteo: returns the requested hourly columns, named as the real API names them."""
    hours = pd.date_range(p["start_date"], pd.Timestamp(p["end_date"]) + pd.Timedelta("23h"),
                          freq="h").strftime("%Y-%m-%dT%H:%M")
    cols = {weather.lead_column(v.rsplit("_previous_day", 1)[0], int(v[-1]))
            if "_previous_day" in v else v: [7.0] * len(hours)
            for v in p["hourly"].split(",")}
    return {"hourly": {"time": list(hours), **cols}}


def test_weather_download_is_incremental(tmp_path: Path) -> None:
    fetch = FakeFetch(_meteo)
    pts = {"colombo": [6.93, 79.86]}
    weather.download(tmp_path, pts, date(2026, 5, 1), date(2026, 5, 2), fetch=fetch,
                     sleep=lambda s: None)
    n = len(fetch.calls)
    weather.download(tmp_path, pts, date(2026, 5, 1), date(2026, 5, 3), fetch=fetch,
                     sleep=lambda s: None)
    assert [c[1]["start_date"] for c in fetch.calls[n:]] == ["2026-05-03", "2026-05-03"]
    assert len(pd.read_csv(tmp_path / "weather" / "actual_colombo.csv")) == 3 * 24


def test_http_retries_then_raises_and_does_not_retry_400() -> None:
    class Resp:
        def __init__(self, code: int) -> None:
            self.status_code, self.text = code, "x"

        def json(self) -> Any:
            return {"ok": 1}

    class Sess(requests.Session):
        def __init__(self, codes: list[int]) -> None:
            super().__init__()
            self.codes = codes

        def get(self, *a: Any, **k: Any) -> Any:  # type: ignore[override]
            return Resp(self.codes.pop(0))

    waits: list[float] = []
    assert http.get_json("u", session=Sess([500, 200]), sleep=waits.append) == {"ok": 1}
    assert waits == [5]
    with pytest.raises(http.FetchError):
        http.get_json("u", session=Sess([400]), sleep=waits.append)
    with pytest.raises(http.FetchError):
        http.get_json("u", tries=2, session=Sess([503, 503]), sleep=waits.append)


# ---------------------------------------------------------------- calendar
def test_calendar_vesak_2026() -> None:
    cal = calendar.build_calendar(date(2026, 4, 29), date(2026, 5, 4), EVENTS).set_index("date")
    assert cal.loc[date(2026, 5, 1), "poya"]
    assert cal.loc[date(2026, 5, 2), "holiday"] and not cal.loc[date(2026, 5, 2), "poya"]
    assert cal.loc[date(2026, 4, 30), "adjacent"] and not cal.loc[date(2026, 5, 4), "adjacent"]
    assert cal.loc[date(2026, 5, 2), "event"] == "vesak_2026"
    assert cal.loc[date(2026, 5, 2), "curtailment"] and not cal.loc[date(2026, 5, 2), "outage"]


def test_events_file_loads() -> None:
    ev = {e["id"]: e for e in calendar.load_events()}
    assert {"vesak_2026", "poson_2026", "blackout_2026_10", "rooftop_off_2025_04"} <= set(ev)
    assert all(ev[i]["curtailment"] for i in ("vesak_2026", "poson_2026", "blackout_2026_10"))


def test_weather_backfills_a_new_lead_without_refetching_the_rest(tmp_path: Path) -> None:
    fetch = FakeFetch(_meteo)
    pts = {"colombo": [6.93, 79.86]}
    weather.download(tmp_path, pts, date(2026, 5, 1), date(2026, 5, 2), leads=(0, 1),
                     fetch=fetch, sleep=lambda s: None)
    f = tmp_path / "weather" / "forecast_colombo.csv"
    assert "cloud_cover_previous_day2" not in pd.read_csv(f).columns
    n = len(fetch.calls)
    weather.download(tmp_path, pts, date(2026, 5, 1), date(2026, 5, 2), leads=(0, 1, 2),
                     fetch=fetch, sleep=lambda s: None)
    new_calls = fetch.calls[n:]
    assert len(new_calls) == 1  # only the missing day2 columns, only for the forecast file
    assert all(c.endswith("_previous_day2") for c in new_calls[0][1]["hourly"].split(","))
    df = pd.read_csv(f)
    assert len(df) == 48 and df["cloud_cover_previous_day2"].notna().all()
    built = weather.build_forecast(tmp_path)
    assert set(built["issue_lead"]) == {"day0", "day1", "day2"}


def test_weather_labels_are_corrected_to_whole_utc_hours(tmp_path: Path) -> None:
    """Open-Meteo labels 00:00 UTC as 05:00 Colombo time (really 05:30)."""
    (tmp_path / "weather").mkdir()
    row = dict.fromkeys(weather.VARS, 1.0)
    pd.DataFrame([{"time_lk": "2026-03-10T05:00", **row}]).to_csv(
        tmp_path / "weather" / "actual_colombo.csv", index=False)
    assert weather.build_actual(tmp_path)["ts"].tolist() == [pd.Timestamp("2026-03-10T00:00Z")]
