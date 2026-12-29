import logging
import time
from collections import defaultdict

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from services.shared.config import settings
from services.shared.database import get_session

logger = logging.getLogger(__name__)

ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://localhost:3000",
]

RATE_LIMIT = 120
RATE_WINDOW = 60.0
AI_RATE_LIMIT = 20
AI_PREFIXES = ("/v1/assistant", "/v1/voice")
NAVIGATION_RATE_LIMIT = 10
NAVIGATION_PREFIX = "/v1/navigation/"

_buckets: dict[str, list[float]] = defaultdict(list)


def _check_rate(key: str, limit: int, now: float) -> bool:
    """Return True if the request is allowed under the sliding window."""
    bucket = _buckets[key]
    cutoff = now - RATE_WINDOW
    _buckets[key] = bucket = [t for t in bucket if t > cutoff]
    if len(bucket) >= limit:
        return False
    bucket.append(now)
    return True


def register_middleware(app: FastAPI) -> None:
    """Register the shared middleware: CORS (open to the local origins in dev only), a per-IP rate
    limit, and request logging.
    """
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS if settings.ENV == "dev" else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def rate_limit(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        """Reject requests with 429 when an IP sends too many per minute: a general limit, and
        tighter limits for the AI and the navigation endpoints. Not applied in the dev and test
        environments.
        """
        if settings.ENV in ("test", "dev"):
            return await call_next(request)
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        path = request.url.path
        if any(path.startswith(p) for p in AI_PREFIXES):
            if not _check_rate(f"ai:{client_ip}", AI_RATE_LIMIT, now):
                return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
        if path.startswith(NAVIGATION_PREFIX):
            if not _check_rate(f"navigation:{client_ip}", NAVIGATION_RATE_LIMIT, now):
                return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
        if not _check_rate(client_ip, RATE_LIMIT, now):
            return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
        return await call_next(request)

    @app.middleware("http")
    async def log_requests(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        """Log the method, path, status and duration of each request (health checks are skipped)."""
        start = time.monotonic()
        response: Response = await call_next(request)
        elapsed_ms = (time.monotonic() - start) * 1000
        if request.url.path != "/health":
            logger.info(
                "%s %s %d %.0fms",
                request.method,
                request.url.path,
                response.status_code,
                elapsed_ms,
            )
        return response


async def check_db() -> bool:
    """Return True if the database is reachable."""
    try:
        async for session in get_session():
            await session.execute(text("SELECT 1"))
            return True
    except Exception as exc:
        logger.warning("Database health check failed (exception_type=%s)", type(exc).__name__)
        return False
    return False


async def service_health(service: str) -> JSONResponse:
    """Return 503 when the database is unavailable so deployment health checks fail."""
    db_ok = await check_db()
    return JSONResponse(
        status_code=200 if db_ok else 503,
        content={
            "status": "ok" if db_ok else "degraded",
            "service": service,
            "db": "up" if db_ok else "down",
        },
    )
