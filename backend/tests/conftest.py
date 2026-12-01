"""Test fixtures.

Tests run against an in-memory SQLite database via aiosqlite. The models
use SQLAlchemy's portable ``Uuid`` type so no dialect-specific code is
required. Production migrations continue to target PostgreSQL only.
"""
from collections.abc import AsyncGenerator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.database.connection import get_db
from app.main import app
from app.models import Base

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

@pytest_asyncio.fixture(autouse=True)
def reset_rate_limiters():
    """Clear rate-limit state before each test.

    Rate limiters are module-level singletons on ``api.v1.auth``. Test
    order would otherwise matter — a test that exhausts the login limiter
    would 429 every subsequent login test.
    """
    from app.api.v1.auth import login_limiter, register_limiter

    login_limiter.reset()
    register_limiter.reset()

    
@pytest_asyncio.fixture
async def engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(engine) -> AsyncGenerator[AsyncSession, None]:
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(db_session) -> AsyncGenerator[AsyncClient, None]:
    async def _get_db_override():
        yield db_session

    app.dependency_overrides[get_db] = _get_db_override
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()