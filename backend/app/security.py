"""Security middleware and dependencies: rate limiting, security headers, body size limit, API-key auth."""
from __future__ import annotations

import secrets
import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, Header, HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from .config import Settings, get_settings


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding-window, per-client-IP limiter (in-memory; suitable for a single instance)."""

    def __init__(self, app, limit_per_minute: int):
        super().__init__(app)
        self.limit = limit_per_minute
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    async def dispatch(self, request: Request, call_next):
        if not request.url.path.startswith("/api") or request.url.path == "/api/health":
            return await call_next(request)
        key = request.client.host if request.client else "unknown"
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.limit:
                retry = int(60 - (now - q[0])) + 1
                return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429, headers={"Retry-After": str(retry)})
            q.append(now)
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        response.headers.setdefault("Cache-Control", "no-store")
        return response


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_bytes: int):
        super().__init__(app)
        self.max_bytes = max_bytes

    async def dispatch(self, request: Request, call_next):
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > self.max_bytes:
            return JSONResponse({"detail": "Request body too large"}, status_code=413)
        return await call_next(request)


def require_role(*roles: str):
    """Role-scoped API-key auth. Demo mode: open access (localhost only, clearly labelled).

    Production: ADMIN_API_KEY grants role "admin"; VIEWER_API_KEY grants role "viewer" (read-only).
    """

    def dependency(x_api_key: str | None = Header(default=None), settings: Settings = Depends(get_settings)) -> str:
        if settings.app_mode == "demo":
            return "demo"
        keys = {"admin": settings.admin_api_key, "viewer": settings.viewer_api_key}
        if not settings.admin_api_key or not settings.admin_api_key.get_secret_value():
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Server misconfigured: ADMIN_API_KEY is required in production mode")
        if not x_api_key:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing API key", headers={"WWW-Authenticate": "ApiKey"})
        for role, secret in keys.items():
            if secret and secret.get_secret_value() and secrets.compare_digest(x_api_key.encode(), secret.get_secret_value().encode()):
                if role in roles:
                    return role
                raise HTTPException(status.HTTP_403_FORBIDDEN, f"Role '{role}' may not perform this action")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key", headers={"WWW-Authenticate": "ApiKey"})

    return dependency


require_admin = require_role("admin")
require_reader = require_role("admin", "viewer")
