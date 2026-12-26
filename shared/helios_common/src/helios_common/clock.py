"""Single source of "now" for every service: none calls the wall clock directly.

Modes, from env ``HELIOS_CLOCK``:
  * ``real`` (default) — wall-clock UTC.
  * ``sim`` — starts at ``HELIOS_SIM_START`` (ISO 8601, UTC if no offset) and runs
    ``HELIOS_SIM_SPEED`` times faster than real time (default 1).
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta


def _parse_utc(text: str) -> datetime:
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


@dataclass
class Clock:
    """Real or simulated UTC clock. ``monotonic`` is injectable for tests."""

    mode: str = "real"
    sim_start: datetime | None = None
    speed: float = 1.0
    monotonic: Callable[[], float] = field(default=time.monotonic)
    _t0: float = field(init=False)

    def __post_init__(self) -> None:
        if self.mode not in ("real", "sim"):
            raise ValueError(f"unknown clock mode {self.mode!r}")
        if self.mode == "sim" and self.sim_start is None:
            raise ValueError("sim clock needs sim_start")
        if self.speed <= 0:
            raise ValueError("speed must be > 0")
        self._t0 = self.monotonic()

    def now(self) -> datetime:
        """Current time, timezone-aware UTC."""
        if self.mode == "real":
            return datetime.now(UTC)
        assert self.sim_start is not None
        elapsed = (self.monotonic() - self._t0) * self.speed
        return self.sim_start + timedelta(seconds=elapsed)

    def sleep_until(self, t: datetime) -> None:
        """Block until the clock reads ``t`` (scaled down by speed in sim mode)."""
        remaining = (t - self.now()).total_seconds()
        if remaining > 0:
            time.sleep(remaining / (self.speed if self.mode == "sim" else 1.0))


def from_env(env: dict[str, str] | None = None) -> Clock:
    e = os.environ if env is None else env
    mode = e.get("HELIOS_CLOCK", "real")
    if mode == "sim":
        start = _parse_utc(e["HELIOS_SIM_START"])
        return Clock("sim", start, float(e.get("HELIOS_SIM_SPEED", "1")))
    return Clock(mode)


_default: Clock | None = None


def default() -> Clock:
    global _default
    if _default is None:
        _default = from_env()
    return _default


def now() -> datetime:
    return default().now()


def sleep_until(t: datetime) -> None:
    default().sleep_until(t)
