import time
import uuid
from typing import Any, cast
import structlog
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from src.application.enrichment_service import UserNotFoundError

# Get structured logger
logger = structlog.get_logger()

# =====================================================================
# JAVA COMPARISON: ExceptionHandler & Filter vs FastAPI Middleware
# In Spring Boot, you'd use a `@ControllerAdvice` + `@ExceptionHandler`
# to catch exceptions globally and map them to HTTP responses.
# In FastAPI, we register exception handlers directly on the app instance.
# For request tracing, we use `BaseHTTPMiddleware` (similar to Servlet Filters).
# =====================================================================


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Filter/Middleware to inject Request ID and log duration of requests.

    Standard industry practice for cloud-native microservice observability.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Generate a unique Request ID (UUID)
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))

        # Bind request_id to context-local logger, so every log statement
        # in this request thread contains the requestId automatically!
        # Similar to logback's MDC (Mapped Diagnostic Context).
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        start_time = time.perf_counter()

        # Call next handler in chain (equivalent to filterChain.doFilter in Java)
        response = await call_next(request)

        duration = time.perf_counter() - start_time

        # Log request completion with structured variables (JSON output in production)
        logger.info(
            "request_processed",
            path=request.url.path,
            method=request.method,
            status_code=response.status_code,
            duration_ms=round(duration * 1000, 2),
        )

        # Inject the Request ID header into response
        response.headers["X-Request-ID"] = request_id
        return response


# Global Exception Handlers
# These are mapped to specific exceptions. Checked vs Unchecked mapping in Java.


async def user_not_found_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """Maps domain UserNotFoundError to HTTP 404 Not Found."""
    user_exc = cast(UserNotFoundError, exc)
    logger.warning("user_not_found", user_id=user_exc.user_id, path=request.url.path)
    return JSONResponse(
        status_code=404,
        content={"detail": str(user_exc), "error_code": "USER_NOT_FOUND"},
    )


async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Fallback handler to map uncaught errors to HTTP 500 Internal Server Error."""
    # Log the complete stack trace and details
    logger.exception("internal_server_error", path=request.url.path, error=str(exc))
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An unexpected internal server error occurred.",
            "error_code": "INTERNAL_SERVER_ERROR",
        },
    )
