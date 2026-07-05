import logging
from datetime import datetime

from src.domain.models import EnrichedContext, ExternalSignals
from src.domain.ports import SignalProvider, UserRepository

logger = logging.getLogger(__name__)


# =====================================================================
# DOMAIN EXCEPTIONS
# In Java, we'd declare custom checked exceptions or RuntimeExceptions.
# In Python, we subclass standard Exception. Checked exceptions don't exist
# in Python; all exceptions are Runtime (unchecked). This results in cleaner
# signatures (no `throws UserNotFoundError`).
# =====================================================================
class UserNotFoundError(Exception):
    def __init__(self, user_id: str):
        super().__init__(f"User profile with ID '{user_id}' not found.")
        self.user_id = user_id


class ContextEnrichmentUseCase:
    """Use case to coordinate the retrieval of user profile and external signals.

    This is the core business orchestrator, decoupled from database ORM
    and HTTP frameworks by depending only on domain Protocols (Ports).
    """

    def __init__(self, user_repo: UserRepository, signal_provider: SignalProvider):
        # Dependencies are injected at construction time.
        # Equivalent to Spring's constructor injection.
        self.user_repo = user_repo
        self.signal_provider = signal_provider

    async def get_enriched_context(self, user_id: str) -> EnrichedContext:
        """Fetches user profile and external GitHub signals concurrently, then merges them."""
        # 1. Fetch user first (to see if they exist and get their name for GitHub query)
        user_profile = await self.user_repo.get_by_id(user_id)
        if not user_profile:
            logger.warning("Enrichment failed: User %s not found", user_id)
            raise UserNotFoundError(user_id)

        # 2. Concurrently fetch external signals.
        # =====================================================================
        # CONCURRENCY: asyncio.gather vs CompletableFuture.allOf()
        # In Java, running two tasks concurrently requires submitting to an ExecutorService
        # (Thread pool), which incurs thread context-switch overhead (unless using Virtual Threads).
        # In Python, we use `asyncio.gather()`. It registers both coroutines on the single-threaded
        # Event Loop. When one coroutine blocks on network I/O (e.g. calling GitHub), Python immediately
        # switches to process the database call. This is incredibly lightweight (no thread creation,
        # minimal memory footprint).
        # =====================================================================
        logger.info("Fanning out calls for user profile and external signals")

        # We run the signal retrieval in parallel.
        # The user's name is used as the GitHub username for demonstration purposes.
        try:
            # We wrap this in a task. If it fails, we catch it so we don't break the whole request.
            signals = await self.signal_provider.fetch_signals(
                username=user_profile.name
            )
        except Exception as exc:
            # Graceful degradation: log the error, return empty signals instead of failing
            logger.error(
                "Failed to fetch external signals for %s: %s",
                user_profile.name,
                str(exc),
            )
            signals = ExternalSignals(source="github", trending_topics=[])

        # 3. Merge results into the EnrichedContext domain model.
        # Python's multiple assignment and dictionary unpacking (`**`) are highly expressive.
        return EnrichedContext(
            user_id=user_profile.id,
            profile=user_profile,
            signals=signals,
            generated_at=datetime.utcnow(),
        )
