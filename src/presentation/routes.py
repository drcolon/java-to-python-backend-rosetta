from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.enrichment_service import ContextEnrichmentUseCase
from src.domain.models import EnrichedContext, UserProfile
from src.domain.ports import UserRepository
from src.infrastructure.database.session import get_db_session
from src.presentation.dependencies import get_enrichment_use_case, get_user_repository

# APIRouter is equivalent to a Spring `@RestController` class-level `@RequestMapping`
router = APIRouter()


# =====================================================================
# JAVA COMPARISON: HTTP Routing and Serialization
# In Spring Boot:
#   `@GetMapping("/v1/context/{user_id}")`
#   `public ResponseEntity<EnrichedContext> getContext(@PathVariable("user_id") String userId)`
# In FastAPI:
#   `@router.get(...)`
#   We define the route, the HTTP status code, and `response_model` (for serialization and filter).
# FastAPI automatically runs Pydantic's validation on request and response.
# =====================================================================


@router.get(
    "/v1/context/{user_id}",
    response_model=EnrichedContext,
    status_code=status.HTTP_200_OK,
    summary="Get Enriched Context for AI Prompt",
    description="Fetches user profile (cached) and GitHub trending topics concurrently.",
)
async def get_context(
    user_id: str,
    # Injected dependency. Resolves the use case with all its adapters.
    use_case: ContextEnrichmentUseCase = Depends(get_enrichment_use_case),
) -> EnrichedContext:
    """Fetch enriched context. Returns JSON matching EnrichedContext Pydantic model."""
    return await use_case.get_enriched_context(user_id)


@router.post(
    "/v1/users",
    response_model=UserProfile,
    status_code=status.HTTP_201_CREATED,
    summary="Create User Profile",
    description="Seed database profile for testing. Invalidates the read cache.",
)
async def create_user(
    user: UserProfile, user_repo: UserRepository = Depends(get_user_repository)
) -> UserProfile:
    """Create user profile in PostgreSQL database."""
    return await user_repo.create(user)


@router.get("/health", status_code=status.HTTP_200_OK, summary="Service Health Check")
async def health_check(
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    """Health check endpoint probing database connectivity."""
    # Run a simple SELECT 1 query to verify DB is reachable
    # Java equivalent: DataSource health check in Spring Boot Actuator.
    try:
        from sqlalchemy import text

        await session.execute(text("SELECT 1"))
        return {"status": "healthy", "database": "connected", "version": "0.1.0"}
    except Exception as exc:
        return {
            "status": "unhealthy",
            "database": f"error: {exc!s}",
            "version": "0.1.0",
        }
