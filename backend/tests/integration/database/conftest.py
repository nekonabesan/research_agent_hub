import os
from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    url = make_url(os.environ["TEST_DATABASE_URL"])
    if url.host != "db-test" or url.database != "research_agent_test":
        raise RuntimeError(
            "Database tests must use the isolated research_agent_test database on db-test"
        )

    engine = create_async_engine(url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()
    await engine.dispose()
