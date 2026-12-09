"""
MediPick Core — Rate limiting (slowapi), shared by both backends.

Each backend builds its own limiter (they are separate processes with
different default limits). Storage is in-process memory by default — no
Redis (zero-cost rule); set RATE_LIMIT_STORAGE_URI only if one is ever added.
"""
from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from medipick_core.config import get_core_settings


def get_real_client_ip(request: Request) -> str:
    """Real client IP behind trusted proxies (Cloudflare / Cloud Run / Nginx)."""
    cf_ip = request.headers.get("CF-Connecting-IP")
    if cf_ip:
        return cf_ip.strip()
    x_forwarded_for = request.headers.get("X-Forwarded-For")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return get_remote_address(request)


def build_limiter(default_limit: str) -> Limiter:
    return Limiter(
        key_func=get_real_client_ip,
        default_limits=[default_limit],
        storage_uri=get_core_settings().RATE_LIMIT_STORAGE_URI,
    )


async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={
            "success": False,
            "error": "RATE_LIMIT_EXCEEDED",
            "message": "Too many requests. Please slow down and try again shortly.",
            "statusCode": status.HTTP_429_TOO_MANY_REQUESTS,
        },
    )


def setup_rate_limiting(app: FastAPI, limiter: Limiter) -> None:
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
    app.add_middleware(SlowAPIMiddleware)
