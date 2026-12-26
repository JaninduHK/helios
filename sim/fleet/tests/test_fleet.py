import pandas as pd
import yaml

from helios_fleet.build import FLEET_FILE, build_fleet, variant

CFG = yaml.safe_load(FLEET_FILE.read_text(encoding="utf-8"))


def test_fleet_matches_the_platform_spec_and_is_repeatable() -> None:
    f = build_fleet(CFG)
    pd.testing.assert_frame_equal(f, build_fleet(CFG))
    assert len(f) == 40 and f["plant_id"].is_unique
    assert f["plant_id"].str.fullmatch(r"P[0-9]{4,6}").all()
    g, r = f[f["type"] == "ground"], f[f["type"] == "rooftop"]
    assert len(g) == 10 and g["capacity_kw"].between(1000, 10000).all()
    assert len(r) == 30 and r["capacity_kw"].between(250, 1000).all()
    assert r["has_battery"].any() and not g["has_battery"].any()


def test_every_tariff_fits_the_plant_type_and_size() -> None:
    for p in build_fleet(CFG).itertuples():
        t = CFG["tariffs"][p.tariff_scheme]
        assert t["type"] == p.type and t["kw"][0] <= p.capacity_kw <= t["kw"][1]
        assert p.tariff_lkr_per_kwh == t["lkr_per_kwh"]


def test_rooftop_heavy_fleet_is_about_85_percent_rooftop() -> None:
    f = build_fleet(variant(CFG, "rooftop_heavy"))
    roof = f.loc[f["type"] == "rooftop", "capacity_kw"].sum() / f["capacity_kw"].sum()
    assert 0.83 < roof < 0.87 and f["plant_id"].is_unique
    assert len(build_fleet(CFG)) == 40          # the main fleet is not changed by the variant
