import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver

logger = logging.getLogger(__name__)


def create_memory_checkpointer() -> MemorySaver:
    """インメモリのチェックポインターを生成する（テスト・ローカル検証用）。"""
    return MemorySaver()


@asynccontextmanager
async def create_series_checkpointer(
    postgres_uri: str | None = None,
) -> AsyncIterator[BaseCheckpointSaver[Any]]:
    """
    直列実行グラフ用のチェックポインターを非同期コンテキストマネージャとして提供する。
    postgres_uri が指定された場合は AsyncPostgresSaver を使用し、未指定または接続不可時は MemorySaver へフォールバックする。
    """
    uri = postgres_uri or os.getenv("POSTGRES_URI") or os.getenv("DATABASE_URL")
    if not uri:
        logger.info("POSTGRES_URI が未設定のため MemorySaver を使用します。")
        yield create_memory_checkpointer()
        return

    try:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        async with AsyncPostgresSaver.from_conn_string(uri) as saver:
            await saver.setup()
            yield saver
    except Exception:
        logger.warning(
            "AsyncPostgresSaver の初期化に失敗したため MemorySaver へフォールバックします。",
            exc_info=True,
        )
        yield create_memory_checkpointer()
