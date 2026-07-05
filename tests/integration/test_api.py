from typing import Any, AsyncGenerator
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from src.domain.models import ExternalSignals
from src.infrastructure.database.session import get_db_session
from src.main import app
from src.presentation.dependencies import get_signal_provider

# =====================================================================
# JAVA COMPARISON: @SpringBootTest vs FastAPI Dependency Overrides
# In Spring, writing integration tests requires loading the ApplicationContext,
# often using `@SpringBootTest` and `@MockBean` to replace services.
# In FastAPI, we override dependencies dynamically by modifying the
# `app.dependency_overrides` dictionary.
# This does NOT require complex configurations or slow container bootups.
# Testing is done using standard HTTP clients (httpx) calling the app directly in-memory.
# =====================================================================


@pytest.fixture
def mock_signal_provider() -> AsyncMock:
    from src.domain.ports import SignalProvider

    provider = AsyncMock(spec=SignalProvider)
    # Set default mock return value
    provider.fetch_signals.return_value = ExternalSignals(
        source="github", trending_topics=["rust", "python"]
    )
    return provider


@pytest_asyncio.fixture(autouse=True)
async def setup_dependencies(
    test_db_session: Any, mock_signal_provider: AsyncMock
) -> AsyncGenerator[None, None]:
    """Overrides real database and external clients with our test fixtures/mocks.

    Similar to Spring Boot's @MockBean.
    """
    # Override DB session to use our SQLite memory session fixture
    app.dependency_overrides[get_db_session] = lambda: test_db_session

    # Override Signal Provider to use our mock
    app.dependency_overrides[get_signal_provider] = lambda: mock_signal_provider

    yield

    # Clear overrides after each test to prevent leaking test state
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def http_client() -> AsyncGenerator[AsyncClient, None]:
    """Test HTTP client that routes requests directly to FastAPI without launching a socket server.

    Equivalent to Spring's MockMvc / WebTestClient.
    """
    # We use ASGITransport to route HTTP requests directly through FastAPI's ASGI interface in-process.
    # We must mock the app.state.http_client to prevent the lifespan startup from breaking.
    # In modern httpx (v0.28+), we pass transport=ASGITransport(app=app) instead of app=app directly.
    app.state.http_client = AsyncMock()  # Mock the client stored in state

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client


@pytest.mark.asyncio
async def test_create_user_and_fetch_enriched_context_integration(
    http_client: AsyncClient, mock_signal_provider: AsyncMock
) -> None:
    # 1. Seed a user via POST /v1/users
    user_payload = {
        "id": "usr_test123",
        "name": "Daniel",
        "tier": "pro",
        "preferences": {"language": "es", "tone": "friendly"},
    }

    response = await http_client.post("/v1/users", json=user_payload)
    assert response.status_code == 201

    created_user = response.json()
    assert created_user["id"] == "usr_test123"
    assert created_user["preferences"]["language"] == "es"

    # 2. Query enriched context via GET /v1/context/{user_id}
    # This runs the full Clean Architecture flow: presentation -> application -> DB & mock external signal API
    response = await http_client.get("/v1/context/usr_test123")
    assert response.status_code == 200

    context = response.json()
    assert context["user_id"] == "usr_test123"
    assert context["profile"]["name"] == "Daniel"
    assert context["signals"]["trending_topics"] == ["rust", "python"]
    assert context["signals"]["source"] == "github"

    # Verify the signal provider mock was called with the correct parameters
    mock_signal_provider.fetch_signals.assert_awaited_once_with(username="Daniel")


@pytest.mark.asyncio
async def test_get_context_returns_404_when_user_not_found(
    http_client: AsyncClient,
) -> None:
    # Query non-existent user. Exception handler should catch and map to 404
    response = await http_client.get("/v1/context/usr_non_existent")
    assert response.status_code == 404

    detail = response.json()
    assert detail["error_code"] == "USER_NOT_FOUND"
    assert "not found" in detail["detail"]
