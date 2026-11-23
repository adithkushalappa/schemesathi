"""Per-IP daily rate limit and an answer cache, both in process memory."""

from __future__ import annotations

import datetime as dt
import threading
from collections import OrderedDict

from fastapi import Request


def client_ip(request: Request) -> str:
    # Cloud Run / Vercel put the real client first in X-Forwarded-For.
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class DailyLimiter:
    # ponytail: per-instance memory. Cloud Run may run several instances, each with its own
    # counter, and a restart resets it. Move to Redis/Firestore if abuse becomes real.
    def __init__(self, per_day: int) -> None:
        self.per_day = per_day
        self.day = dt.date.today()
        self.counts: dict[str, int] = {}
        self.lock = threading.Lock()

    def hit(self, key: str) -> tuple[bool, int]:
        """Count one request. Returns (allowed, remaining)."""
        with self.lock:
            today = dt.date.today()
            if today != self.day:
                self.day, self.counts = today, {}
            n = self.counts.get(key, 0)
            if n >= self.per_day:
                return False, 0
            self.counts[key] = n + 1
            return True, self.per_day - n - 1


class LRUCache:
    def __init__(self, size: int = 512) -> None:
        self.size = size
        self.data: OrderedDict[str, object] = OrderedDict()
        self.lock = threading.Lock()

    def get(self, key: str):
        with self.lock:
            if key in self.data:
                self.data.move_to_end(key)
                return self.data[key]
            return None

    def put(self, key: str, value: object) -> None:
        with self.lock:
            self.data[key] = value
            self.data.move_to_end(key)
            if len(self.data) > self.size:
                self.data.popitem(last=False)
