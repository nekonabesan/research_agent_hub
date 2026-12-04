"""
make test TEST_PATH=tests/unit/agent/test_graph.py
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.language_models import BaseChatModel

from research_agent.agents.finalize_agent import FinalizeAgent
from research_agent.agents.graph import ResearchGraph
from research_agent.agents.research_agent import ResearchAgent
from research_agent.agents.supervisor import SubTask, Supervisor, SupervisorDecision
from research_agent.agents.web_agent import WebAgent
from research_agent.models.agents.state import AgentOutput, ResearchGraphState


@pytest.fixture
def mock_llm() -> MagicMock:
    return MagicMock(spec=BaseChatModel)


@pytest.fixture
def mock_supervisor() -> MagicMock:
    supervisor = MagicMock(spec=Supervisor)
    supervisor.decide = AsyncMock()
    return supervisor


@pytest.fixture
def mock_research_agent() -> MagicMock:
    agent = MagicMock(spec=ResearchAgent)

    async def _run_research(state: ResearchGraphState) -> dict[str, object]:
        inst = state.get("instruction", "default")
        content = f"完了: {inst}"
        return {
            "events": [{"agent": "research", "summary": content}],
            "agent_outputs": [AgentOutput(agent_type="research", content=content)],
            "agent_type": "research",
            "current_node": "research_agent",
            "error": None,
        }

    agent.run = AsyncMock(side_effect=_run_research)
    return agent


@pytest.fixture
def mock_web_agent() -> MagicMock:
    agent = MagicMock(spec=WebAgent)

    async def _run_web(state: ResearchGraphState) -> dict[str, object]:
        inst = state.get("instruction", "default")
        content = f"Web完了: {inst}"
        return {
            "events": [{"agent": "web", "summary": content}],
            "agent_outputs": [AgentOutput(agent_type="web", content=content)],
            "agent_type": "web",
            "current_node": "web_agent",
            "error": None,
        }

    agent.run = AsyncMock(side_effect=_run_web)
    return agent


@pytest.fixture
def mock_finalize_agent() -> MagicMock:
    agent = MagicMock(spec=FinalizeAgent)

    async def _run_finalize(
        state: ResearchGraphState,
        emit_stream: object = None,
    ) -> dict[str, object]:
        if callable(emit_stream):
            emit_stream({"kind": "content", "content": "全タスク統合回答"})
            emit_stream({"kind": "finish", "content": "stop"})
        return {
            "events": [{"agent": "finalize", "summary": "全タスク統合回答"}],
            "agent_outputs": [AgentOutput(agent_type="finalize", content="全タスク統合回答")],
            "agent_type": "finalize",
            "current_node": "finalize",
            "error": None,
        }

    agent.run = AsyncMock(side_effect=_run_finalize)
    return agent


@pytest.fixture
def initial_state() -> ResearchGraphState:
    return {
        "request": {"query": "複数のNMPC論文と最新Web事例を並列比較して"},
        "events": [],
        "error": None,
        "agent_type": "supervisor",
        "current_node": "start",
        "route": "direct",
        "tool_budget": 5,
        "agent_outputs": [],
    }


class TestResearchGraphParallelSpawn:
    """Send API によるタスク単位並列スポーンの統合ユニットテスト。"""

    @pytest.mark.asyncio
    async def test_parallel_spawn_dispatches_multiple_workers_and_aggregates_outputs(
        self,
        mock_llm: MagicMock,
        mock_supervisor: MagicMock,
        mock_research_agent: MagicMock,
        mock_web_agent: MagicMock,
        mock_finalize_agent: MagicMock,
        initial_state: ResearchGraphState,
    ) -> None:
        """1ターンで論文2本 + Web1件の計3タスクを並列スポーンし、全結果が自動集約されること。"""
        mock_supervisor.decide.side_effect = [
            SupervisorDecision(
                reasoning="論文2本とWeb動向を同時に並列調査する",
                tasks=[
                    SubTask(route="research", instruction="論文Aの数式抽出"),
                    SubTask(route="research", instruction="論文Bの実験比較"),
                    SubTask(route="web", instruction="最新実装トレンド検索"),
                ],
            ),
            SupervisorDecision(
                reasoning="3件の並列調査結果が揃ったため完了",
                tasks=[],
            ),
        ]

        graph = ResearchGraph(
            llm=mock_llm,
            supervisor=mock_supervisor,
            research_agent=mock_research_agent,
            web_agent=mock_web_agent,
            finalize_agent=mock_finalize_agent,
        ).compile()

        final_state = await graph.ainvoke(initial_state)

        # Supervisorは2回（スポーン指示 + 完了判断）、ResearchAgentは2回、WebAgentは1回呼ばれること
        assert mock_supervisor.decide.await_count == 2
        assert mock_research_agent.run.await_count == 2
        assert mock_web_agent.run.await_count == 1
        mock_finalize_agent.run.assert_awaited_once()

        # 予算が3消費されて 5 -> 2 になっていること
        assert final_state["tool_budget"] == 2

        # operator.add により3つの並列結果 + finalize結果の計4件が集約されていること
        contents = [out.content for out in final_state["agent_outputs"]]
        assert "完了: 論文Aの数式抽出" in contents
        assert "完了: 論文Bの実験比較" in contents
        assert "Web完了: 最新実装トレンド検索" in contents
        assert "全タスク統合回答" in contents

    @pytest.mark.asyncio
    async def test_slices_tasks_to_remaining_tool_budget(
        self,
        mock_llm: MagicMock,
        mock_supervisor: MagicMock,
        mock_research_agent: MagicMock,
        mock_web_agent: MagicMock,
        mock_finalize_agent: MagicMock,
        initial_state: ResearchGraphState,
    ) -> None:
        """Supervisorが3タスク要求しても、tool_budget=2 なら2タスクだけがスポーンされ、次ターンで予算0により終了すること。"""
        limited_state: ResearchGraphState = {
            **initial_state,
            "tool_budget": 2,
        }

        mock_supervisor.decide.return_value = SupervisorDecision(
            reasoning="3本の論文を調査したい",
            tasks=[
                SubTask(route="research", instruction="論文1"),
                SubTask(route="research", instruction="論文2"),
                SubTask(route="research", instruction="論文3"),
            ],
        )

        graph = ResearchGraph(
            llm=mock_llm,
            supervisor=mock_supervisor,
            research_agent=mock_research_agent,
            web_agent=mock_web_agent,
            finalize_agent=mock_finalize_agent,
        ).compile()

        final_state = await graph.ainvoke(limited_state)

        # 予算2の分だけ2タスクが実行され、3つ目の「論文3」は切り捨てられる
        assert mock_research_agent.run.await_count == 2
        assert final_state["tool_budget"] == 0
        assert final_state["current_node"] == "finalize"
