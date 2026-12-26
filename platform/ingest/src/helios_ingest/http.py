"""Polite HTTP for public services: one request at a time, a pause, retry with back-off."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import requests

from helios_common.log import get_logger

USER_AGENT = "SLIIT IT4010 research project (solar curtailment forecasting)"
log = get_logger("ingest", "ingest.http")


class FetchError(RuntimeError):
    """Raised when a request still fails after all retries, or is rejected (HTTP 400)."""


def get_json(url: str, params: dict[str, Any] | None = None, *, tries: int = 5,
             timeout: float = 120, session: requests.Session | None = None,
             sleep: Callable[[float], None] = time.sleep) -> Any:
    """GET and decode JSON. Back-off 5 s, 10 s, ... between tries; 400 is not retried."""
    s = session or requests.Session()
    for i in range(tries):
        try:
            r = s.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 400:
                raise FetchError(f"HTTP 400 {url}: {r.text[:300]}")
            log.warning("http retry", extra={"extra_fields": {"url": url, "status": r.status_code}})
        except requests.RequestException as e:
            err = type(e).__name__
            log.warning("http retry", extra={"extra_fields": {"url": url, "error": err}})
        sleep(5 * (i + 1))
    raise FetchError(f"failed after {tries} tries: {url} {params}")
