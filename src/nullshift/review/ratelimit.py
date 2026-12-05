"""Per-client rate limit (API-04, B10). A sliding window in memory. The gateway can import `RateLimit` too."""
from __future__ import annotations

import hashlib
import threading
import time
from collections import deque
from collections.abc import Callable, Mapping

MESSAGE = "Too many requests. Wait a few seconds and try again."


class RateLimit:
    """Allow `limit` requests per `window` seconds for each client key.
    A caller that rotates its token or address is limited only by `max_keys` (new keys get 429 when it is full).
    shortcut: state lives in one process, so with N workers the real limit is N times higher. Share it in Redis then."""

    def __init__(self, limit: int = 1200, window: float = 60.0, max_keys: int = 10_000,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.limit, self.window, self.max_keys, self.clock = limit, window, max_keys, clock
        self.hits: dict[str, deque[float]] = {}
        self.lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = self.clock()
        with self.lock:
            if key not in self.hits and len(self.hits) >= self.max_keys:
                self.hits = {k: d for k, d in self.hits.items() if d and now - d[-1] < self.window}
                if len(self.hits) >= self.max_keys:
                    return False  # table full of live keys: refuse a new one. A 429 releases nothing
            q = self.hits.setdefault(key, deque())
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True

    def retry_after(self) -> int:
        return max(1, int(self.window))


def client_key(headers: Mapping[str, str], host: str | None) -> str:
    """A Bearer client is keyed by a hash of its token, a browser by its address. The token is never stored."""
    a = headers.get("authorization")
    return "t:" + hashlib.sha256(a.encode()).hexdigest()[:16] if a else "ip:" + (host or "?")
