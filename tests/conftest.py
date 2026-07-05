import asyncio
from typing import AsyncGenerator, Generator

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.infrastructure.database.tables import Base

# =====================================================================
# JAVA COMPARISON: JUnit Fixtures vs Pytest Fixtures
# In JUnit, you'd use `@BeforeEach`, `@AfterEach` or rules to setup databases.
# In Pytest, everything is a `fixture`. A fixture is a function that can be
# injected into test functions by name.
# Pytest uses dependency injection based on parameter names.
# A fixture can `yield` a resource (like a DB connection), and pytest will
# execute everything after the yield as teardown code (closing connections).
# =====================================================================


# Scope=session means this fixture runs once for the whole test execution
@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Create an instance of the default event loop for each test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def test_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Creates a temporary in-memory SQLite database for integration tests.

    This avoids needing a running PostgreSQL instance for fast integration tests!
    We use SQLite in async mode (sqlite+aiosqlite).
    """
    # SQLite in-memory async connection string
    # In-memory database starts fresh for every test run
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    # Create tables dynamically based on SQLAlchemy models (equivalent to Hibernate hbm2ddl=create)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async_session = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with async_session() as session:
        yield session

    # Clean up / close engine
    await engine.dispose()
