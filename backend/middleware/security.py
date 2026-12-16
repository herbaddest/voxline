"""Lightweight security middleware.

* CSRF guard — browser sessions use an httpOnly SameSite=Lax cookie. Any state-changing request
  that relies on that cookie must also carry the `X-Requested-With: voxline` header, which a
  cross-site form cannot set. Bearer-token clients and the Palpluss payment callback are exempt.
* Rate limiting — a small in-memory sliding window for authentication endpoints. For multiple
  backend instances, replace with a shared store (e.g. Redis).
* Security headers on every response.
"""
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from core.config import settings

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_EXEMPT_PATHS = {"/api/payments/palpluss/webhook"}
RATE_LIMITED = {"/api/auth/login": (10, 60), "/api/auth/register": (5, 60),
                # Each M-Pesa prompt costs a Palpluss fee and Palpluss allows 2 per phone per minute.
                "/api/payments/palpluss/stk/topup": (6, 60), "/api/payments/palpluss/stk/order": (6, 60)}


class SecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self._hits: dict[tuple[str, str], deque] = defaultdict(deque)

    def _client_ip(self, request: Request) -> str:
        # Behind Cloudflare the visitor's address is in CF-Connecting-IP (the API itself is never exposed directly).
        cf = request.headers.get("cf-connecting-ip")
        if cf:
            return cf.strip()
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def _rate_limited(self, request: Request) -> bool:
        rule = RATE_LIMITED.get(request.url.path)
        if not rule or request.method != "POST":
            return False
        limit, window = rule
        key = (request.url.path, self._client_ip(request))
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] > window:
            hits.popleft()
        if len(hits) >= limit:
            return True
        hits.append(now)
        return False

    async def dispatch(self, request: Request, call_next):
        if request.method not in SAFE_METHODS and request.url.path not in CSRF_EXEMPT_PATHS:
            uses_cookie = settings.COOKIE_NAME in request.cookies
            has_bearer = request.headers.get("authorization", "").lower().startswith("bearer ")
            if uses_cookie and not has_bearer and request.headers.get("x-requested-with") != "voxline":
                return JSONResponse({"detail": "Missing CSRF header"}, status_code=403)

        if self._rate_limited(request):
            return JSONResponse({"detail": "Too many attempts. Please wait a minute and try again."}, status_code=429)

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        return response
