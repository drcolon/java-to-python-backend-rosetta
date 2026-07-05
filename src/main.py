from contextlib import asynccontextmanager
from typing import AsyncGenerator

import httpx
import structlog
from fastapi import FastAPI

from src.application.enrichment_service import UserNotFoundError
from src.presentation.middleware import (
    RequestLoggingMiddleware,
    global_exception_handler,
    user_not_found_exception_handler,
)
from src.presentation.routes import router

# =====================================================================
# OBSERVABILITY: Configure structlog (Structured Logging)
# In Spring Boot, logging is handled by Logback/SLF4J configured via XML.
# In Python, we configure `structlog` programmatically.
# It merges local context variables (like our Request ID) and prints
# structured key-value pairs (or JSON in production).
# =====================================================================
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,  # Merges request_id bound by middleware
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.dev.ConsoleRenderer(),  # Colorized developer console output
    ],
    logger_factory=structlog.PrintLoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()


# =====================================================================
# JAVA COMPARISON: Application Lifecycle & Lifespan Context Manager
# In Spring, startup/shutdown logic is handled by `@PostConstruct`/`@PreDestroy`
# or event listeners.
# In FastAPI, we use a single `asynccontextmanager` called "lifespan".
# Code before `yield` runs on application startup.
# Code after `yield` runs on application shutdown.
# This makes it easy to setup connection pools and HTTP client lifecycles cleanly.
# =====================================================================
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Startup Phase:
    logger.info("Initializing context-enrichment-svc", version="0.1.0")

    # 1. Initialize global httpx AsyncClient. Reuses connections via HTTP pooling.
    # We store it in app.state so presentation dependencies can retrieve it.
    app.state.http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(5.0),
        limits=httpx.Limits(max_keepalive_connections=5, max_connections=20),
    )

    yield  # The application runs while suspended here

    # Shutdown Phase:
    logger.info("Shutting down context-enrichment-svc")

    # Close connection pools to prevent memory/connection leaks
    await app.state.http_client.aclose()


# Initialize the FastAPI App instance
app = FastAPI(
    title="Context Enrichment Service",
    description="Microservice to fetch and merge user context signals for LLM ingestion.",
    version="0.1.0",
    lifespan=lifespan,
)

# =====================================================================
# LANGUAGE PARADIGM: Python's GIL & Concurrency Model
# Python uses a Global Interpreter Lock (GIL).
# This means that even with multi-core CPUs, only ONE OS thread can execute
# Python bytecode at a time.
# Therefore, multi-threading in Python is NOT optimal for CPU-bound tasks.
# However, for I/O-bound tasks (network calls, DB queries), Python's `asyncio`
# (coroutine-based cooperative multitasking) is extremely efficient.
# It runs on a single event loop, avoiding thread overhead and locking issues.
# Our FastAPI application runs on this Event Loop (Uvicorn).
# =====================================================================

# Register Middleware (Servlet Filters equivalent)
app.add_middleware(RequestLoggingMiddleware)

# Register Exception Handlers (ControllerAdvice equivalent)
app.add_exception_handler(UserNotFoundError, user_not_found_exception_handler)
app.add_exception_handler(Exception, global_exception_handler)

# Include Routers
app.include_router(router)
