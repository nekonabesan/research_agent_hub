import os
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine


@pytest_asyncio.fixture
async def async_engine() -> AsyncEngine:
    # ※ テスト用DBの接続文字列（環境変数名などはプロジェクトに合わせて調整）
    database_url = os.environ["DATABASE_URL"]
    engine = create_async_engine(database_url)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(async_engine: AsyncEngine):
    async with async_engine.connect() as conn:
        trans = await conn.begin()

        session = AsyncSession(
            bind=conn,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )

        yield session

        await session.close()
        await trans.rollback()
