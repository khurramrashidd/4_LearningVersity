"""Usage guard: per-visitor (IP address) limits over a rolling hour, plus
daily caps on keyed free-tier services for the whole app, so a public link
cannot exhaust the free quotas."""

from __future__ import annotations

import threading
import time
from collections import deque
from datetime import date

from . import config

HOUR = 3600.0


class UsageGuard:
    def __init__(self, limits: dict[str, int] | None = None, daily: dict[str, int] | None = None, clock=time.time):
        self.limits = {"ai": config.AI_PER_HOUR, "pdf": config.PDF_PER_HOUR, "login": config.LOGIN_PER_HOUR,
                       "post": config.POSTS_PER_HOUR, "feedback": config.FEEDBACK_PER_HOUR,
                       "check": config.CHECK_PER_HOUR, "data": config.DATA_PER_HOUR, "sync": config.SYNC_PER_HOUR,
                       **(limits or {})}
        self.daily = daily or {"cloud_text": config.CLOUD_TEXT_PER_DAY}
        self._clock = clock
        self._events: dict[tuple[str, str], deque] = {}
        self._day = date.today()
        self._daily_used: dict[str, int] = {}
        self._lock = threading.Lock()

    def _window(self, visitor: str, action: str) -> deque:
        q = self._events.setdefault((visitor, action), deque())
        cutoff = self._clock() - HOUR
        while q and q[0] < cutoff:
            q.popleft()
        return q

    def remaining(self, visitor: str, action: str) -> int:
        with self._lock:
            return max(0, self.limits[action] - len(self._window(visitor, action)))

    def try_use(self, visitor: str, action: str, count: int = 1) -> bool:
        with self._lock:
            q = self._window(visitor, action)
            if len(q) + count > self.limits[action]:
                return False
            now = self._clock()
            q.extend([now] * count)
            return True

    def minutes_until_free(self, visitor: str, action: str) -> int:
        with self._lock:
            q = self._window(visitor, action)
            if not q:
                return 60 if self.limits[action] <= 0 else 0
            return max(1, int((q[0] + HOUR - self._clock()) // 60) + 1)

    def allow_daily(self, bucket: str) -> bool:
        with self._lock:
            today = date.today()
            if today != self._day:
                self._day, self._daily_used = today, {}
            used = self._daily_used.get(bucket, 0)
            if used >= self.daily.get(bucket, 0):
                return False
            self._daily_used[bucket] = used + 1
            return True
