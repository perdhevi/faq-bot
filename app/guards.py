"""Abuse protection for the public API: per-IP rate limiting and a request-body size cap.

Both are in-process, which is fine for this single-worker app. Put the same limits on the
reverse proxy as well (see Caddyfile / README) so abusive traffic is dropped before it
reaches Python.
"""
from __future__ import annotations

import threading
import time
from collections import deque

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse


class RateLimiter:
    """Sliding-window limit: at most `limit` hits per `window` seconds per key (client IP)."""

    def __init__(self, limit: int, window: float = 60.0, max_keys: int = 10_000):
        self.limit, self.window, self.max_keys = limit, window, max_keys
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        if self.limit <= 0:  # 0 disables the limit
            return True
        now = time.monotonic()
        cutoff = now - self.window
        with self._lock:
            if len(self._hits) >= self.max_keys:
                self._prune(cutoff)
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True

    def _prune(self, cutoff: float) -> None:
        """Drop idle clients; if still full (many IPs at once), start over rather than grow forever."""
        for k in [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]:
            del self._hits[k]
        if len(self._hits) >= self.max_keys:
            self._hits.clear()


class BodySizeLimit:
    """ASGI middleware: reject request bodies over `max_bytes` without reading them into memory.

    Checks Content-Length up front, and also counts streamed (chunked) bodies as they arrive.
    """

    def __init__(self, app, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        for name, value in scope.get("headers", []):
            if name == b"content-length":
                try:
                    too_big = int(value) > self.max_bytes
                except ValueError:
                    too_big = True
                if too_big:
                    return await self._reject(scope, receive, send)

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise HTTPException(413, "request body too large")
            return message

        await self.app(scope, limited_receive, send)

    async def _reject(self, scope, receive, send):
        await JSONResponse({"detail": "request body too large"}, status_code=413)(scope, receive, send)
