from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from research_agent.config.settings import settings

# SQLAlchemyの非同期エンジンおよびセッションの設定
engine = create_async_engine(
    settings.database_url,
    echo=False,
)
# 非同期セッションの作成
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)
# 非同期セッションを取得するための依存関数
async def get_session() -> AsyncSession:
    """
    非同期セッションを取得するための依存関数
    Returns:
        AsyncSession: 非同期セッション
    """
    # 非同期セッションを取得して返す
    async with AsyncSessionLocal() as session:
        yield session