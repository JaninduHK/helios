"""Cut the committed 14-day sample from the full raw download (run by hand, not by tests).

    uv run python tests/fixtures/make_sample.py [--data data/data]

Days: 2026-04-24 .. 2026-05-07 local (covers Vesak 2026, 1-2 May). Same layout as the raw data,
so the ingest code reads it unchanged. Raw files are copied, never modified.
"""

from __future__ import annotations

import argparse
import shutil
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

START, DAYS = date(2026, 4, 24), 14
HERE = Path(__file__).resolve().parent
OUT = HERE / "sample_14d"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=HERE.parents[1] / "data" / "data")
    a = ap.parse_args()
    days = [START + timedelta(i) for i in range(DAYS)]
    OUT.mkdir(exist_ok=True)
    shutil.copy(a.data / "plants.csv", OUT / "plants.csv")
    for kind in ("actual", "dayahead"):
        src = a.data / "raw" / kind
        missing = [d for d in days if not (src / f"{d}.csv").exists()]
        if missing:
            print(f"{kind}: {len(missing)} days not downloaded yet, skipped")
            continue
        (OUT / "raw" / kind).mkdir(parents=True, exist_ok=True)
        for d in days:
            shutil.copy(src / f"{d}.csv", OUT / "raw" / kind / f"{d}.csv")
        print(f"{kind}: {len(days)} days")
    (OUT / "weather").mkdir(exist_ok=True)
    lo, hi = str(days[0]), str(days[-1] + timedelta(1))
    for f in sorted((a.data / "weather").glob("*.csv")):
        w = pd.read_csv(f)
        w[(w["time_lk"] >= lo) & (w["time_lk"] < hi)].to_csv(OUT / "weather" / f.name, index=False)
    print(f"weather: {len(list((OUT / 'weather').glob('*.csv')))} files")


if __name__ == "__main__":
    main()
