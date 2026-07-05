from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# =====================================================================
# JAVA COMPARISON: DataSource / HikariCP vs SQLAlchemy Async Engine
# In Java, Spring Boot manages connection pools using HikariCP.
# In Python, `create_async_engine` creates a pool of connections automatically.
# We must use `postgresql+asyncpg` as the driver to ensure the engine is fully async.
# Standard `postgresql` (psycopg2) is blocking (sync) and would block Python's event loop!
# =====================================================================

# Dummy URL to be overridden by config at runtime
DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres"

# Create engine with connection pooling parameters
engine = create_async_engine(
    DATABASE_URL,
    echo=False,  # Set to True to log SQL statements (like show-sql in Hibernate)
    pool_size=10,  # HikariCP maximumPoolSize equivalent
    max_overflow=5,  # Allowed connections beyond pool_size under load
    pool_recycle=1800,  # Recycle connections after 30 minutes
)

# async_sessionmaker acts as a SessionFactory (Hibernate SessionFactory)
async_session_maker = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,  # Prevents SQLAlchemy from reloading objects after commit
)


# =====================================================================
# CONCURRENT CONTEXTS: async generators and context managers
# In Java, transactional database sessions are usually managed by `@Transactional` AOP.
# In Python, we can write an async generator that yields database sessions.
# This works with `async with` (try-with-resources equivalent) to ensure
# sessions are always closed/released back to the pool, even if errors occur.
# =====================================================================
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency injection helper for FastAPI endpoints."""
    # `async with` is the asynchronous equivalent of try-with-resources.
    # It automatically calls session.__aenter__() at startup and session.__aexit__() at exit.
    async with async_session_maker() as session:
        yield session  # Yield returns the session, and suspends execution until the caller is done.
        # Once the caller finishes, execution resumes here and the context manager closes the session.
