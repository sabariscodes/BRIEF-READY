import time
from collections import defaultdict, deque
from threading import Lock
from app.core.exceptions import BriefReadyError


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter per client key."""

    def __init__(
        self,
        max_requests: int = 60,
        window_seconds: int = 60,
        max_keys: int = 10_000,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _evict_stale_keys(self, cutoff: float) -> None:
        stale_keys = [
            k
            for k, q in self._hits.items()
            if not q or q[-1] < cutoff
        ]
        for k in stale_keys:
            del self._hits[k]
        # Bound memory under IP-spray attacks by dropping oldest entries if still over cap.
        while len(self._hits) >= self.max_keys:
            oldest_key = min(self._hits, key=lambda k: self._hits[k][-1] if self._hits[k] else 0.0)
            del self._hits[oldest_key]

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            if key not in self._hits and len(self._hits) >= self.max_keys:
                self._evict_stale_keys(cutoff)
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                raise BriefReadyError(
                    code="RATE_LIMIT_EXCEEDED",
                    message=f"Rate limit exceeded ({self.max_requests} requests per {self.window_seconds}s).",
                    status_code=429,
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
