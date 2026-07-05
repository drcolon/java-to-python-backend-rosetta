from typing import Optional, Protocol, runtime_checkable

from src.domain.models import ExternalSignals, UserProfile

# =====================================================================
# JAVA COMPARISON: INTERFACES vs PROTOCOLS (Structural Typing)
# In Java, interfaces use nominal typing: Class A must explicitly `implements InterfaceI`.
# Python uses "Duck Typing" (if it walks like a duck, it is a duck).
# PEP 544 introduced `typing.Protocol`. It enables *static duck typing*.
# Any class that implements `get_by_id` and `create` with matching signatures
# AUTOMATICALLY implements `UserRepository` without needing an `implements` keyword.
# We add `@runtime_checkable` so we can do `isinstance(obj, UserRepository)` at runtime.
# =====================================================================


@runtime_checkable
class UserRepository(Protocol):
    async def get_by_id(self, user_id: str) -> Optional[UserProfile]:
        """Fetch a user profile by their ID.

        Note: `async def` defines a coroutine function. This is equivalent to returning
        a CompletableFuture<Optional<UserProfile>> in Java.
        """
        ...

    async def create(self, user: UserProfile) -> UserProfile:
        """Persist a new user profile."""
        ...


@runtime_checkable
class SignalProvider(Protocol):
    async def fetch_signals(self, username: str) -> ExternalSignals:
        """Fetch real-time signals from an external API (e.g., GitHub activity)."""
        ...
