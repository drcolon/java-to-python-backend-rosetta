from unittest.mock import AsyncMock

import pytest

from src.application.enrichment_service import (
    ContextEnrichmentUseCase,
    UserNotFoundError,
)
from src.domain.models import ExternalSignals, UserPreferences, UserProfile, UserTier

# =====================================================================
# JAVA COMPARISON: Mockito vs unittest.mock.AsyncMock
# In Java JUnit/Mockito, you'd write:
#   `UserRepository mockRepo = mock(UserRepository.class);`
#   `when(mockRepo.getById(anyString())).thenReturn(userProfile);`
# In Python, we use the standard library's `unittest.mock.AsyncMock`.
# Because Python is dynamic, we don't even need to mock a specific interface,
# but we can pass `spec=UserRepository` to verify our mocks conform to the Ports.
# Calling `AsyncMock()` creates an object that returns a coroutine when called,
# allowing standard `await` syntax.
# =====================================================================


@pytest.fixture
def mock_user_repo() -> AsyncMock:
    from src.domain.ports import UserRepository

    return AsyncMock(spec=UserRepository)


@pytest.fixture
def mock_signal_provider() -> AsyncMock:
    from src.domain.ports import SignalProvider

    return AsyncMock(spec=SignalProvider)


@pytest.fixture
def use_case(
    mock_user_repo: AsyncMock, mock_signal_provider: AsyncMock
) -> ContextEnrichmentUseCase:
    """Injects mocks into the orchestrator under test."""
    return ContextEnrichmentUseCase(
        user_repo=mock_user_repo, signal_provider=mock_signal_provider
    )


@pytest.mark.asyncio
async def test_enrichment_success_happy_path(
    use_case: ContextEnrichmentUseCase,
    mock_user_repo: AsyncMock,
    mock_signal_provider: AsyncMock,
) -> None:
    # 1. Arrange (Mock inputs and behaviors)
    test_user = UserProfile(
        id="usr_123",
        name="Daniel",
        tier=UserTier.PRO,
        preferences=UserPreferences(language="en", tone="technical"),
    )
    test_signals = ExternalSignals(
        source="github", trending_topics=["python", "fastapi"]
    )

    # Mocking return values (AsyncMock automatically returns coroutine)
    mock_user_repo.get_by_id.return_value = test_user
    mock_signal_provider.fetch_signals.return_value = test_signals

    # 2. Act
    result = await use_case.get_enriched_context("usr_123")

    # 3. Assert
    assert result.user_id == "usr_123"
    assert result.profile.name == "Daniel"
    assert result.signals.trending_topics == ["python", "fastapi"]

    # Verify mock interactions (Mockito verify equivalent)
    mock_user_repo.get_by_id.assert_awaited_once_with("usr_123")
    mock_signal_provider.fetch_signals.assert_awaited_once_with(username="Daniel")


@pytest.mark.asyncio
async def test_enrichment_user_not_found_raises_domain_exception(
    use_case: ContextEnrichmentUseCase, mock_user_repo: AsyncMock
) -> None:
    # Arrange: User repository returns None (null)
    mock_user_repo.get_by_id.return_value = None

    # Act & Assert: Verify that the proper exception is raised (assertThrows in JUnit)
    with pytest.raises(UserNotFoundError) as exc_info:
        await use_case.get_enriched_context("usr_non_existent")

    assert exc_info.value.user_id == "usr_non_existent"
    assert "not found" in str(exc_info.value)


@pytest.mark.asyncio
async def test_enrichment_graceful_degradation_on_external_api_failure(
    use_case: ContextEnrichmentUseCase,
    mock_user_repo: AsyncMock,
    mock_signal_provider: AsyncMock,
) -> None:
    # Arrange
    test_user = UserProfile(id="usr_123", name="Daniel", tier=UserTier.FREE)
    mock_user_repo.get_by_id.return_value = test_user

    # Mock external service returning an exception (equivalent to Mockito thenThrow)
    mock_signal_provider.fetch_signals.side_effect = Exception("API Connection Timeout")

    # Act
    result = await use_case.get_enriched_context("usr_123")

    # Assert
    # We still get a successful response with the profile, but signals are degraded (empty list)
    assert result.user_id == "usr_123"
    assert result.profile.tier == UserTier.FREE
    assert result.signals.trending_topics == []  # Graceful fallback
    assert result.signals.source == "github"
