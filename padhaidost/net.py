"""Shared HTTP helpers: one client factory, error type, and a server-wide gate
that spaces out keyless Pollinations calls so visitors queue instead of
getting rate-limited."""

from __future__ import annotations

import threading
import time

import httpx

from . import config

USER_AGENT = "PadhaiDost/1.0 (+https://github.com/khurramrashidd/4_LearningVersity; mailto:ibtidaatech@gmail.com; Ibtidaa Tech)"
TIMEOUT = httpx.Timeout(60.0, connect=15.0)


class ServiceError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status

    @property
    def model_missing(self) -> bool:
        text = str(self).lower()
        return self.status == 404 or "decommission" in text or "not found" in text or "does not exist" in text


class Skip(Exception):
    """A service is not configured (no key) or switched off; try the next one."""


def client(transport: httpx.BaseTransport | None = None, timeout: httpx.Timeout = TIMEOUT) -> httpx.Client:
    return httpx.Client(timeout=timeout, transport=transport, headers={"User-Agent": USER_AGENT}, follow_redirects=True)


def error_text(response: httpx.Response) -> str:
    try:
        data = response.json()
        err = data.get("error", data.get("errors", data))
        if isinstance(err, list) and err:
            err = err[0]
        if isinstance(err, dict):
            return str(err.get("message") or err)
        return str(err)
    except Exception:  # noqa: BLE001 - not JSON
        return (response.text or response.reason_phrase or "")[:200]


class Gate:
    """Allows one call every `gap` seconds across the whole server process."""

    def __init__(self, clock=time.monotonic, sleep=time.sleep):
        self._lock = threading.Lock()
        self._next = 0.0
        self._clock = clock
        self._sleep = sleep

    def wait(self, gap: float, max_wait: float) -> None:
        with self._lock:
            now = self._clock()
            start = max(now, self._next)
            delay = start - now
            if delay > max_wait:
                raise ServiceError(f"busy (about {int(delay)} s queue)", 429)
            self._next = start + gap
        if delay > 0:
            self._sleep(delay)

    def penalise(self, seconds: float) -> None:
        """After a 429, push the next slot further back."""
        with self._lock:
            self._next = max(self._next, self._clock() + seconds)


POLLINATIONS_GATE = Gate()


def pollinations_gap() -> float:
    return config.POLLINATIONS_GAP_KEY if config.pollinations_key() else config.POLLINATIONS_GAP_KEYLESS
