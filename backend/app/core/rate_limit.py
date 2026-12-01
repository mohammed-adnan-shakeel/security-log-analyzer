"""Sliding-window rate limiting.

In-memory per-process — appropriate for V1's single-backend deployment.
Multi-worker deployments would give each worker its own quota; the
correctness impact (users hitting 2× the limit) is documented and
accepted until a shared Redis-backed limiter is warranted.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from fastapi import HTTPException, Request, status

from app.core.http import client_ip

_PRUNE_INTERVAL_SECONDS = 60


@dataclass
class SlidingWindowLimiter:
    max_requests: int
    window_seconds: int
    _buckets: dict[str, list[float]] = field(default_factory=dict, init=False)
    _last_prune: float = field(default=0.0, init=False)

    def check(self, key: str) -> tuple[bool, float]:
        """Record an attempt. Returns (allowed, retry_after_seconds)."""
        now = time.time()
        cutoff = now - self.window_seconds

        if now - self._last_prune > _PRUNE_INTERVAL_SECONDS:
            self._last_prune = now
            self._buckets = {
                k: [t for t in timestamps if t > cutoff]
                for k, timestamps in self._buckets.items()
            }
        
            self._buckets = {
                k: timestamps
                for k, timestamps in self._buckets.items()
                if timestamps
            }

        timestamps = self._buckets.setdefault(key, [])
        timestamps[:] = [t for t in timestamps if t > cutoff]

        if len(timestamps) >= self.max_requests:
            retry_after = max(
                0.0,
                timestamps[0] + self.window_seconds - now,
            )
            return False, retry_after

        timestamps.append(now)
        return True, 0.0

    def reset(self) -> None:
        """Clear all buckets. Test helper."""
        self._buckets.clear()
        self._last_prune = 0.0


def rate_limit_dep(
    limiter: SlidingWindowLimiter,
) -> Callable[[Request], Awaitable[None]]:
    """Build a FastAPI dependency enforcing ``limiter`` per client IP."""

    async def _dep(request: Request) -> None:
        allowed, retry_after = limiter.check(client_ip(request))
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please try again later.",
                headers={"Retry-After": str(max(1, int(retry_after) + 1))},
            )

    return _dep