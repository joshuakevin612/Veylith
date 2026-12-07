"""Tiny in-process rate limiter. Owner: Dev A.

Good enough for one API process (the free-tier setup). With several processes,
move this to Postgres or Redis.
"""

import threading
import time
from collections import defaultdict, deque

from starlette.requests import Request

from app.config import get_settings


def client_key(request: Request) -> str:
    """The caller's IP, for rate limiting.

    Behind a proxy (Render), request.client is the proxy, so every caller would share one
    limit. With TRUSTED_PROXY_HOPS=N, the Nth address from the right of X-Forwarded-For is
    used: that one was added by our own proxy and cannot be forged by the caller (entries
    further left can). Without enough entries, fall back to the direct peer.
    """
    peer = request.client.host if request.client else "unknown"
    hops = get_settings().trusted_proxy_hops
    if hops <= 0:
        return peer
    chain = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",")]
    chain = [part for part in chain if part]
    if len(chain) < hops:
        return peer
    return chain[-hops][:64]


class RateLimiter:
    def __init__(self, limit: int, per_seconds: float) -> None:
        self.limit = limit
        self.per = per_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > self.per:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            if len(self._hits) > 10_000:  # forget idle keys so memory stays bounded
                for stale in [k for k, v in self._hits.items() if not v]:
                    del self._hits[stale]
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


webhook_limiter = RateLimiter(limit=120, per_seconds=60)
