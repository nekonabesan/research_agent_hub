import os

import pytest
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy.engine import make_url

from research_agent.agents.checkpointer import checkpoint_connection_string
from research_agent.agents.graph import ResearchGraph, ResearchGraphState


@pytest.mark.asyncio
async def test_postgres_checkpointer_persists_and_restores_thread() -> None:
    # テスト専用PostgreSQLだけへ接触し、LangGraphの保存・復元を実動作で検証する。
    test_url = os.environ.get("TEST_DATABASE_URL")
    if test_url is None:
        pytest.skip("TEST_DATABASE_URL is required for isolated PostgreSQL tests")
    parsed_url = make_url(test_url)
    if parsed_url.host != "db-test" or parsed_url.database != "research_agent_test":
        pytest.fail("LangGraph checkpointer tests must use the isolated research_agent_test database")
    connection_url = checkpoint_connection_string(test_url)
    assert connection_url.startswith("postgresql://")

    async def runner(request: dict[str, object]) -> list[dict[str, object]]:
        return [{"kind": "content", "content": f"answer:{request['message']}"}]

    async with AsyncPostgresSaver.from_conn_string(connection_url) as saver:
        await saver.setup()
        graph = ResearchGraph(runner, saver).compile()
        config = {"configurable": {"thread_id": "integration-checkpoint-thread"}}
        state: ResearchGraphState = {
            "request": {"message": "persistent"},
            "events": [],
            "error": None,
        }

        result = await graph.ainvoke(state, config=config)
        snapshot = await graph.aget_state(config)

        assert result["events"][0]["content"] == "answer:persistent"
        assert snapshot.values["events"][0]["content"] == "answer:persistent"
