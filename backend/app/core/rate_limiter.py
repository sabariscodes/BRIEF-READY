import time
from collections import defaultdict, deque
from threading import Lock
from app.core.exceptions import BriefReadyError


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter per client key."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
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
