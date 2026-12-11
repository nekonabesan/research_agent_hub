"""
make test TEST_PATH=tests/unit/agent/series/test_checkpointer.py
"""
import pytest
from langgraph.checkpoint.memory import MemorySaver

from research_agent.agents.series.checkpointer import (
    create_memory_checkpointer,
    create_series_checkpointer,
)


def test_create_memory_checkpointer() -> None:
    saver = create_memory_checkpointer()
    assert isinstance(saver, MemorySaver)


@pytest.mark.asyncio
async def test_create_series_checkpointer_without_uri(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("POSTGRES_URI", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    async with create_series_checkpointer() as saver:
        assert isinstance(saver, MemorySaver)


@pytest.mark.asyncio
async def test_create_series_checkpointer_fallback_on_invalid_uri() -> None:
    async with create_series_checkpointer(postgres_uri="postgresql://invalid:5432/nonexistent") as saver:
        assert isinstance(saver, MemorySaver)
