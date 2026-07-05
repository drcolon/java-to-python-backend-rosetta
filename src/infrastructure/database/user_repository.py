from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from src.domain.models import UserPreferences, UserProfile, UserTier
from src.infrastructure.cache import cached_async, user_cache
from src.infrastructure.database.tables import UserTable

# =====================================================================
# JAVA COMPARISON: Implementing Protocols / Interfaces
# In Java, you'd write: `public class SqlUserRepository implements UserRepository`.
# In Python, we simply write `class SqlUserRepository:` and the type system
# (via mypy and typing.Protocol) verifies structural conformance.
# =====================================================================


class SqlUserRepository:
    def __init__(self, session: AsyncSession):
        # AsyncSession is equivalent to a JPA EntityManager or Hibernate Session
        self.session = session

    # We apply our custom cached decorator to the read operation.
    # Note that `user_cache` is passed to the decorator generator.
    @cached_async(user_cache)
    async def get_by_id(self, user_id: str) -> Optional[UserProfile]:
        """Fetch a user profile by ID, using the TTL cache.

        If it's a cache hit, this method's body is skipped entirely!
        """
        # SQLAlchemy 2.0 uses select(Table) instead of session.query(Table)
        # select() returns a query object, which we execute asynchronously.
        # This is equivalent to JPA Criteria API or JPQL.
        stmt = select(UserTable).where(UserTable.id == user_id)
        result = await self.session.execute(stmt)

        # scalars().first() retrieves the first row as an object instance
        db_user = result.scalars().first()

        # Truthiness Check: `db_user` is a Truthy value if not None.
        # Java equivalent: `if (dbUser != null)`
        if db_user:
            return self._to_domain(db_user)
        return None

    async def create(self, user: UserProfile) -> UserProfile:
        """Create a user profile. Invalidation of the cache is done on write."""
        # Convert domain model to database mapped table row
        db_user = UserTable(
            id=user.id,
            name=user.name,
            tier=user.tier.value,
            preferences={
                "language": user.preferences.language,
                "tone": user.preferences.tone,
            },
        )

        # add() marks the object as dirty/new in the Session unit of work (Identity Map pattern)
        self.session.add(db_user)

        # commit() flushes changes to the DB and commits the transaction.
        await self.session.commit()

        # Invalidate the cache key for this user to avoid stale cache reads.
        # Key format matches wrapper logic: "get_by_id:(user_id,):[]"
        cache_key = f"get_by_id:('{user.id}',):[]"
        user_cache.invalidate(cache_key)

        return user

    # =====================================================================
    # PARSING / TRANSLATION LAYER
    # In Clean Architecture, the database adapter should not expose DB entities.
    # We map the database row (UserTable) into a pure domain model (UserProfile).
    # This prevents DB changes from leaking into the domain layer.
    # =====================================================================
    def _to_domain(self, db_user: UserTable) -> UserProfile:
        return UserProfile(
            id=db_user.id,
            name=db_user.name,
            tier=UserTier(db_user.tier),
            preferences=UserPreferences(
                language=db_user.preferences.get("language", "en"),
                tone=db_user.preferences.get("tone", "professional"),
            ),
            created_at=db_user.created_at,
        )
