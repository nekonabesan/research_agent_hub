import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from research_agent.config.settings import settings

logger = logging.getLogger(__name__)

_SETUP_COMPLETED = False


def checkpoint_connection_string(
    database_url: str | None = None,
) -> str:
    """
    SQLAlchemyのasyncpg接続URLを
    Psycopg3互換URLへ変換する。

    Args:
        database_url: SQLAlchemyのasyncpg接続URL。

    Returns:
        Psycopg3互換のPostgreSQL接続URL。
    """
    # 接続URLが指定されていない場合は設定値を使用する。
    url = database_url or settings.database_url
    # 接続URLが空の場合はエラーを発生させる。
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not configured"
        )
    # asyncpg用のスキームをPsycopg3互換のスキームに変換する。
    if url.startswith("postgresql+asyncpg://"):
        return url.replace(
            "postgresql+asyncpg://",
            "postgresql://",
            1,
        )
    # psycopg用のスキームをPsycopg3互換のスキームに変換する。
    if url.startswith("postgresql+psycopg://"):
        return url.replace(
            "postgresql+psycopg://",
            "postgresql://",
            1,
        )
    # 変換不要な接続URLはそのまま返す。
    return url


@asynccontextmanager
async def postgres_checkpointer(
    database_url: str | None = None,
) -> AsyncIterator[AsyncPostgresSaver]:
    """
    PostgreSQL Checkpointerの
    ライフサイクル管理。
    
    Args:
        database_url: SQLAlchemyのasyncpg接続URL。

    Yields:
        初期化済みのPostgreSQL Checkpointer。
    """
    # LangGraphの厳格なMsgPack設定を環境変数に反映する。
    global _SETUP_COMPLETED
    # 環境変数は文字列で設定する。
    os.environ["LANGGRAPH_STRICT_MSGPACK"] = (
        "true"
        if settings.langgraph_strict_msgpack
        else "false"
    )
    # 接続URLをPsycopg3互換の形式に変換する。
    connection_string = checkpoint_connection_string(
        database_url
    )
    # 接続URLとMsgPack設定をログに出力する。
    logger.info(
        "LANGGRAPH STRICT MSGPACK=%s",
        settings.langgraph_strict_msgpack,
    )
    # Checkpointerの初期化状態をログに出力する。
    logger.info(
        "CHECKPOINTER DB=%s",
        connection_string,
    )
    # PostgreSQL Checkpointerを作成し、初期化してから呼び出し元に渡す。
    async with AsyncPostgresSaver.from_conn_string(
        connection_string,
    ) as saver:
        # Checkpointerの初期化状態をログに出力する。
        logger.info("CHECKPOINTER INITIALIZED=True")
        # スキーマの初期化はプロセス内で一度だけ実行する。
        if not _SETUP_COMPLETED:
            # スキーマ初期化の開始をログに出力する。
            logger.info("Initializing LangGraph checkpoint schema")
            # Checkpoint用のスキーマを初期化する。
            await saver.setup()
            # スキーマ初期化の完了を記録する。
            _SETUP_COMPLETED = True
        # 初期化済みのCheckpointerを呼び出し元に渡す。
        yield saver