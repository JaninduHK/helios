"""helios-ingest command line.

  helios-ingest plants   [--data DIR]
  helios-ingest dispatch --kind actual|dayahead --start D --end D [--refetch-incomplete]
  helios-ingest weather  --start D --end D
  helios-ingest build    [--data DIR] [--out DIR] [--cal-start D] [--cal-end D]

Download commands talk to public services one request at a time. `build` is offline.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from helios_common import config
from helios_ingest import build, pucsl, weather


def _root() -> Path:
    return config.repo_root(Path.cwd())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="helios-ingest", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=None, help="raw data folder (default data/data)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plants")
    d = sub.add_parser("dispatch")
    d.add_argument("--kind", choices=list(pucsl.KINDS), default="actual")
    d.add_argument("--refetch-incomplete", action="store_true")
    w = sub.add_parser("weather")
    for p in (d, w):
        p.add_argument("--start", type=date.fromisoformat, required=True)
        p.add_argument("--end", type=date.fromisoformat, required=True)
        p.add_argument("--pause", type=float, default=1.0)
    w.add_argument("--leads", default="0,1,2", help="forecast leads in days, e.g. 0,1,2")
    b = sub.add_parser("build")
    b.add_argument("--out", type=Path, default=None, help="derived tables (default data/derived)")
    b.add_argument("--cal-start", type=date.fromisoformat, default=date(2024, 1, 1))
    b.add_argument("--cal-end", type=date.fromisoformat, default=date(2027, 12, 31))
    a = ap.parse_args(argv)

    data = a.data or _root() / "data" / "data"
    if a.cmd == "plants":
        print(pucsl.download_plants(data))  # noqa: T201 - CLI output
    elif a.cmd == "dispatch":
        got = pucsl.download_dispatch(data, a.kind, a.start, a.end,
                                      refetch_incomplete=a.refetch_incomplete, pause=a.pause)
        print(f"{len(got)} days fetched")  # noqa: T201
    elif a.cmd == "weather":
        points = config.load()["weather_points"]
        leads = tuple(int(k) for k in a.leads.split(","))
        n = len(weather.download(data, points, a.start, a.end, leads=leads, pause=a.pause))
        print(f"{n} files")  # noqa: T201
    else:
        out = a.out or _root() / "data" / "derived"
        report = build.build_all(data, out, a.cal_start, a.cal_end)
        json.dump(report, sys.stdout, indent=2)
        print()  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
