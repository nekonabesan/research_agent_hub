"""
make test TEST_PATH=tests/unit/agent/series/test_graph.py
"""
import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from research_agent.agents.series.graph import SeriesResearchGraph
from research_agent.agents.series.supervisor import SubTask, SupervisorDecision
from research_agent.models.agents.state import AgentOutput


@pytest.mark.asyncio
async def test_series_graph_executes_multiple_tasks_strictly_sequentially() -> None:
    """
    複数タスク（3件）が並列ではなく1件ずつ直列実行され、
    同時実行数が常に1であり、最後にFinalizeへ到達することを検証する。
    """
    active_workers = 0
    max_concurrent_workers = 0
    execution_order: list[str] = []

    mock_supervisor = MagicMock()
    mock_supervisor.decide = AsyncMock(
        return_value=SupervisorDecision(
            tasks=[
                SubTask(route="web", instruction="Task 1"),
                SubTask(route="research", instruction="Task 2"),
                SubTask(route="web", instruction="Task 3"),
            ]
        )
    )

    async def _fake_web_run(state: dict) -> dict:
        nonlocal active_workers, max_concurrent_workers
        active_workers += 1
        max_concurrent_workers = max(max_concurrent_workers, active_workers)
        try:
            await asyncio.sleep(0.01)
            inst = state["instruction"]
            execution_order.append(f"web:{inst}")
            pending = list(state.get("pending_tasks") or [])
            return {
                "events": [{"agent": "web", "summary": inst}],
                "agent_outputs": [AgentOutput(agent_type="web", content=inst, summary=inst)],
                "pending_tasks": pending[1:],
                "agent_type": "web",
                "current_node": "web_agent",
                "error": None,
            }
        finally:
            active_workers -= 1

    async def _fake_research_run(state: dict) -> dict:
        nonlocal active_workers, max_concurrent_workers
        active_workers += 1
        max_concurrent_workers = max(max_concurrent_workers, active_workers)
        try:
            await asyncio.sleep(0.01)
            inst = state["instruction"]
            execution_order.append(f"research:{inst}")
            pending = list(state.get("pending_tasks") or [])
            return {
                "events": [{"agent": "research", "summary": inst}],
                "agent_outputs": [
                    AgentOutput(agent_type="research", content=inst, summary=inst)
                ],
                "pending_tasks": pending[1:],
                "agent_type": "research",
                "current_node": "research_agent",
                "error": None,
            }
        finally:
            active_workers -= 1

    async def _fake_finalize_run(state: dict, emit_stream=None) -> dict:
        execution_order.append("finalize")
        return {
            "events": [{"agent": "finalize", "summary": "done"}],
            "agent_outputs": [AgentOutput(agent_type="finalize", content="Final Answer")],
            "agent_type": "finalize",
            "current_node": "finalize",
            "error": None,
        }

    mock_web = MagicMock()
    mock_web.run = AsyncMock(side_effect=_fake_web_run)

    mock_research = MagicMock()
    mock_research.run = AsyncMock(side_effect=_fake_research_run)

    mock_finalize = MagicMock()
    mock_finalize.run = AsyncMock(side_effect=_fake_finalize_run)

    graph = SeriesResearchGraph(
        llm=MagicMock(),
        supervisor=mock_supervisor,
        research_agent=mock_research,
        web_agent=mock_web,
        finalize_agent=mock_finalize,
    ).compile()

    final_state = await graph.ainvoke(
        {
            "request": {"messages": [{"role": "user", "content": "3テーマ比較"}]},
            "tool_budget": 3,
            "agent_outputs": [],
            "events": [],
        }
    )

    # 同時実行ワーカー数が常に1（完全直列）であること
    assert max_concurrent_workers == 1
    # 指定した順番通りに1件ずつ実行され、最後にfinalizeへ進むこと
    assert execution_order == [
        "web:Task 1",
        "research:Task 2",
        "web:Task 3",
        "finalize",
    ]
    # Supervisorは初回1回のみ呼ばれ、無駄な終了判断呼び出しが発生しないこと
    assert mock_supervisor.decide.await_count == 1
    assert final_state["agent_outputs"][-1].content == "Final Answer"


@pytest.mark.asyncio
async def test_series_graph_direct_answer_skips_workers() -> None:
    mock_supervisor = MagicMock()
    mock_supervisor.decide = AsyncMock(return_value=SupervisorDecision(tasks=[]))

    mock_web = MagicMock()
    mock_web.run = AsyncMock()

    mock_research = MagicMock()
    mock_research.run = AsyncMock()

    mock_finalize = MagicMock()
    mock_finalize.run = AsyncMock(
        return_value={
            "events": [{"agent": "finalize", "summary": "direct"}],
            "agent_outputs": [AgentOutput(agent_type="finalize", content="Direct Answer")],
            "agent_type": "finalize",
            "current_node": "finalize",
            "error": None,
        }
    )

    graph = SeriesResearchGraph(
        llm=MagicMock(),
        supervisor=mock_supervisor,
        research_agent=mock_research,
        web_agent=mock_web,
        finalize_agent=mock_finalize,
    ).compile()

    final_state = await graph.ainvoke(
        {
            "request": {"messages": [{"role": "user", "content": "こんにちは"}]},
            "tool_budget": 3,
            "agent_outputs": [],
            "events": [],
        }
    )

    assert mock_web.run.await_count == 0
    assert mock_research.run.await_count == 0
    assert mock_finalize.run.await_count == 1
    assert final_state["agent_outputs"][-1].content == "Direct Answer"
