from typing import cast
import httpx
from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.enrichment_service import ContextEnrichmentUseCase
from src.infrastructure.database.session import get_db_session
from src.infrastructure.database.user_repository import SqlUserRepository
from src.infrastructure.external.github_client import GitHubSignalProvider

# =====================================================================
# JAVA COMPARISON: Dependency Injection (DI)
# In Spring Boot, DI is done via a Bean Container managed by the application context
# using annotations like `@Component`, `@Autowired`, `@Service`.
# In FastAPI, DI is resolved *per request* using `Depends()`.
# Dependencies are simple callable functions. FastAPI builds a dependency graph
# at startup and resolves them sequentially when a route is called.
# This makes unit testing and mocking trivial (no heavy Spring Boot Test runners needed).
# =====================================================================


async def get_github_client(request: Request) -> httpx.AsyncClient:
    """Retrieves the shared httpx.AsyncClient instance from application state.

    Reuses connection pools, similar to a singleton WebClient bean.
    """
    # The client is attached to the app state during lifespan startup (main.py)
    return cast(httpx.AsyncClient, request.app.state.http_client)


async def get_user_repository(
    session: AsyncSession = Depends(get_db_session),
) -> SqlUserRepository:
    """Instantiates SqlUserRepository injecting the request-scoped DB session."""
    # Depends(get_db_session) guarantees that the DB session is opened
    # and will be closed automatically when the request completes.
    return SqlUserRepository(session)


async def get_signal_provider(
    client: httpx.AsyncClient = Depends(get_github_client),
) -> GitHubSignalProvider:
    """Instantiates GitHubSignalProvider injecting the HTTP client."""
    return GitHubSignalProvider(client)


async def get_enrichment_use_case(
    user_repo: SqlUserRepository = Depends(get_user_repository),
    signal_provider: GitHubSignalProvider = Depends(get_signal_provider),
) -> ContextEnrichmentUseCase:
    """Resolves the orchestrator use case with all its adapters injected."""
    return ContextEnrichmentUseCase(user_repo, signal_provider)
