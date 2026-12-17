"""In-memory sliding-window rate limiter middleware for FastAPI."""

import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict, Tuple

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings


class SlidingWindowRateLimiter(BaseHTTPMiddleware):
    """Per-IP sliding-window rate limiting with separate IoT ingestion budget."""

    def __init__(self, app, enabled: bool = True):
        super().__init__(app)
        self.enabled = enabled
        self._buckets: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    async def dispatch(self, request: Request, call_next):
        if not self.enabled or request.url.path in ("/health", "/docs", "/openapi.json", "/redoc"):
            return await call_next(request)

        settings = get_settings()
        is_iot_ingest = request.url.path.endswith("/iot/readings")
        limit = settings.IOT_RATE_LIMIT_PER_MINUTE if is_iot_ingest else settings.RATE_LIMIT_REQUESTS_PER_MINUTE
        bucket_scope = "iot" if is_iot_ingest else "api"

        client_ip = request.client.host if request.client else "unknown"
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            client_ip = forwarded.split(",")[0].strip()

        now = time.monotonic()
        window_start = now - 60.0
        key = (bucket_scope, client_ip)

        with self._lock:
            q = self._buckets[key]
            while q and q[0] < window_start:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(60 - (now - q[0])))
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Rate limit exceeded. Please retry shortly.",
                        "scope": bucket_scope,
                    },
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)
            remaining = max(0, limit - len(q))

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
