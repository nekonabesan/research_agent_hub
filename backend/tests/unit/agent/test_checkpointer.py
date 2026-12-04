"""
make test TEST_PATH=tests/unit/agent/test_checkpointer.py
"""
import os

import pytest

from research_agent.agents.checkpointer import (
    checkpoint_connection_string,
)


def test_checkpoint_connection_string_asyncpg() -> None:

    url = (
        "postgresql+asyncpg://"
        "user:password@localhost:5432/db"
    )

    result = checkpoint_connection_string(url)

    assert result == (
        "postgresql://"
        "user:password@localhost:5432/db"
    )


def test_checkpoint_connection_string_psycopg() -> None:

    url = (
        "postgresql+psycopg://"
        "user:password@localhost:5432/db"
    )

    result = checkpoint_connection_string(url)

    assert result == (
        "postgresql://"
        "user:password@localhost:5432/db"
    )


def test_checkpoint_connection_string_passthrough() -> None:

    url = (
        "postgresql://"
        "user:password@localhost:5432/db"
    )

    result = checkpoint_connection_string(url)

    assert result == url


def test_checkpoint_connection_string_none_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    from research_agent.agents import checkpointer

    monkeypatch.setattr(
        checkpointer.settings,
        "database_url",
        "",
    )

    with pytest.raises(RuntimeError):
        checkpoint_connection_string(None)


@pytest.mark.asyncio
async def test_postgres_checkpointer_sets_msgpack_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    from research_agent.agents import checkpointer

    class DummySaver:

        setup_called = False

        async def setup(self) -> None:
            self.setup_called = True

    class DummyContextManager:

        async def __aenter__(self):
            return DummySaver()

        async def __aexit__(
            self,
            exc_type,
            exc,
            tb,
        ):
            return None

    monkeypatch.setattr(
        checkpointer.settings,
        "langgraph_strict_msgpack",
        True,
    )

    monkeypatch.setattr(
        checkpointer.AsyncPostgresSaver,
        "from_conn_string",
        lambda *_args, **_kwargs: DummyContextManager(),
    )

    async with checkpointer.postgres_checkpointer(
        "postgresql://test"
    ):
        pass

    assert (
        os.environ["LANGGRAPH_STRICT_MSGPACK"]
        == "true"
    )
