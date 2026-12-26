"""15-minute slot maths and UTC <-> Asia/Colombo conversion (display/calendar only)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

SLOT = timedelta(minutes=15)
LOCAL_TZ = ZoneInfo("Asia/Colombo")


def _require_aware(t: datetime) -> None:
    if t.tzinfo is None:
        raise ValueError("naive datetime: pass timezone-aware times")


def slot_start(t: datetime) -> datetime:
    """Start (UTC) of the 15-min slot containing ``t``."""
    _require_aware(t)
    u = t.astimezone(UTC)
    return u.replace(minute=u.minute - u.minute % 15, second=0, microsecond=0)


def slot_end(t: datetime) -> datetime:
    return slot_start(t) + SLOT


def slot_range(start: datetime, end: datetime) -> Iterator[datetime]:
    """Slot starts in [start, end), start rounded down to a slot boundary."""
    _require_aware(end)
    s = slot_start(start)
    while s < end:
        yield s
        s += SLOT


def to_local(t: datetime) -> datetime:
    _require_aware(t)
    return t.astimezone(LOCAL_TZ)


def to_utc(t: datetime) -> datetime:
    """Aware -> UTC. Naive input is read as Asia/Colombo local time."""
    if t.tzinfo is None:
        t = t.replace(tzinfo=LOCAL_TZ)
    return t.astimezone(UTC)


def local_day_bounds(d: date) -> tuple[datetime, datetime]:
    """UTC [start, end) of a Sri Lankan calendar day (local midnight to midnight)."""
    start = datetime(d.year, d.month, d.day, tzinfo=LOCAL_TZ).astimezone(UTC)
    return start, start + timedelta(days=1)
