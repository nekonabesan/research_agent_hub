"""
make test TEST_PATH=tests/unit/agent/test_graph.py
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.language_models import BaseChatModel

from research_agent.agents.finalize_agent import FinalizeAgent
from research_agent.agents.graph import ResearchGraph
from research_agent.agents.research_agent import ResearchAgent
from research_agent.agents.supervisor import Supervisor, SupervisorDecision
from research_agent.agents.web_agent import WebAgent
from research_agent.models.agents.state import AgentOutput, ResearchGraphState


@pytest.fixture
def mock_llm() -> MagicMock:
    """ベースLLMモック。"""
    return MagicMock(spec=BaseChatModel)


@pytest.fixture
def mock_supervisor() -> MagicMock:
    """Supervisorモック。"""
    supervisor = MagicMock(spec=Supervisor)
    supervisor.decide = AsyncMock()
    return supervisor


@pytest.fixture
def mock_research_agent() -> MagicMock:
    """ResearchAgentモック。"""
    agent = MagicMock(spec=ResearchAgent)
    agent.run = AsyncMock()
    return agent


@pytest.fixture
def mock_web_agent() -> MagicMock:
    """WebAgentモック。"""
    agent = MagicMock(spec=WebAgent)
    agent.run = AsyncMock()
    return agent


@pytest.fixture
def mock_finalize_agent() -> MagicMock:
    """FinalizeAgentモック。"""
    agent = MagicMock(spec=FinalizeAgent)

    async def _default_finalize(
        state: ResearchGraphState,
        emit_stream: object = None,
    ) -> dict[str, object]:
        if callable(emit_stream):
            emit_stream({"kind": "content", "content": "最終的な統合回答です。"})
            emit_stream({"kind": "finish", "content": "stop"})

        existing_events = list(state.get("events") or [])
        existing_outputs = list(state.get("agent_outputs") or [])
        return {
            "events": [*existing_events, {"agent": "finalize", "summary": "最終的な統合回答です。"}],
            "agent_outputs": [
                *existing_outputs,
                AgentOutput(agent_type="finalize", content="最終的な統合回答です。"),
            ],
            "agent_type": "finalize",
            "current_node": "finalize",
            "error": None,
        }

    agent.run = AsyncMock(side_effect=_default_finalize)
    return agent


@pytest.fixture
def initial_state() -> ResearchGraphState:
    """state.py の定義に準拠した初期グラフ状態。"""
    return {
        "request": {"query": "マルチエージェントの最新動向を調査して"},
        "events": [],
        "error": None,
        "agent_type": "supervisor",
        "current_node": "start",
        "route": "direct",
        "tool_budget": 3,
        "agent_outputs": [],
    }


class TestResearchGraph:
    """統合版 ResearchGraph の動的オーケストレーション単体テスト。"""

    @pytest.mark.asyncio
    async def test_direct_route_skips_workers_and_calls_finalize_agent(
        self,
        mock_llm: MagicMock,
        mock_supervisor: MagicMock,
        mock_research_agent: MagicMock,
        mock_web_agent: MagicMock,
        mock_finalize_agent: MagicMock,
        initial_state: ResearchGraphState,
    ) -> None:
        """Supervisorが初回から 'direct' を選んだ場合、調査エージェントを呼ばず FinalizeAgent へ進むこと。"""
        mock_supervisor.decide.return_value = SupervisorDecision(
            reasoning="検索不要な一般的質問のため",
            next_route="direct",
            instruction="直接回答する",
        )

        graph = ResearchGraph(
            llm=mock_llm,
            supervisor=mock_supervisor,
            research_agent=mock_research_agent,
            web_agent=mock_web_agent,
            finalize_agent=mock_finalize_agent,
        ).compile()

        final_state = await graph.ainvoke(initial_state)

        mock_supervisor.decide.assert_awaited_once()
        mock_research_agent.run.assert_not_awaited()
        mock_web_agent.run.assert_not_awaited()
        mock_finalize_agent.run.assert_awaited_once()

        assert final_state["current_node"] == "finalize"
        assert final_state["agent_type"] == "finalize"
        assert final_state["tool_budget"] == 3  # 調査していないため予算は減らない
        assert len(final_state["agent_outputs"]) == 1
        assert final_state["agent_outputs"][0].agent_type == "finalize"

    @pytest.mark.asyncio
    async def test_dynamic_loop_aggregates_agent_outputs_across_workers(
        self,
        mock_llm: MagicMock,
        mock_supervisor: MagicMock,
        mock_research_agent: MagicMock,
        mock_web_agent: MagicMock,
        mock_finalize_agent: MagicMock,
        initial_state: ResearchGraphState,
    ) -> None:
        """動的ループ: supervisor -> research -> supervisor -> web -> supervisor -> finalize の順に遷移し agent_outputs が集約されること。"""
        mock_supervisor.decide.side_effect = [
            SupervisorDecision(
                reasoning="1回目: 学術論文を調査",
                next_route="research",
                instruction="arXiv論文を検索",
            ),
            SupervisorDecision(
                reasoning="2回目: 最新トレンドをWebで補完",
                next_route="web",
                instruction="最新の実装事例をWeb検索",
            ),
            SupervisorDecision(
                reasoning="3回目: 十分な情報が揃ったため終了",
                next_route="direct",
                instruction="収集結果を統合して回答",
            ),
        ]

        research_out = AgentOutput(agent_type="research", content="論文調査結果")
        web_out = AgentOutput(agent_type="web", content="Web調査結果")

        mock_research_agent.run.return_value = {
            "events": [{"agent": "research", "summary": "論文調査結果"}],
            "agent_outputs": [research_out],
            "agent_type": "research",
            "current_node": "research_agent",
            "error": None,
        }
        mock_web_agent.run.return_value = {
            "events": [
                {"agent": "research", "summary": "論文調査結果"},
                {"agent": "web", "summary": "Web調査結果"},
            ],
            "agent_outputs": [research_out, web_out],
            "agent_type": "web",
            "current_node": "web_agent",
            "error": None,
        }

        graph = ResearchGraph(
            llm=mock_llm,
            supervisor=mock_supervisor,
            research_agent=mock_research_agent,
            web_agent=mock_web_agent,
            finalize_agent=mock_finalize_agent,
        ).compile()

        final_state = await graph.ainvoke(initial_state)

        assert mock_supervisor.decide.await_count == 3
        mock_research_agent.run.assert_awaited_once()
        mock_web_agent.run.assert_awaited_once()
        mock_finalize_agent.run.assert_awaited_once()

        assert final_state["tool_budget"] == 1  # 初期3 - 2回調査 = 1
        assert [o.agent_type for o in final_state["agent_outputs"]] == [
            "research",
            "web",
            "finalize",
        ]

    @pytest.mark.asyncio
    async def test_stops_loop_when_tool_budget_exhausted(
        self,
        mock_llm: MagicMock,
        mock_supervisor: MagicMock,
        mock_research_agent: MagicMock,
        mock_web_agent: MagicMock,
        mock_finalize_agent: MagicMock,
        initial_state: ResearchGraphState,
    ) -> None:
        """安全装置: tool_budget が 0 に達した場合、Supervisorが調査を続けようとしても強制的に finalize へ進むこと。"""
        budget_limited_state: ResearchGraphState = {
            **initial_state,
            "tool_budget": 1,
        }

        mock_supervisor.decide.return_value = SupervisorDecision(
            reasoning="さらに論文を検索したい",
            next_route="research",
            instruction="追加の論文検索",
        )
        mock_research_agent.run.return_value = {
            "events": [{"agent": "research", "summary": "1回目の論文結果"}],
            "agent_outputs": [AgentOutput(agent_type="research", content="1回目の論文結果")],
            "agent_type": "research",
            "current_node": "research_agent",
            "error": None,
        }

        graph = ResearchGraph(
            llm=mock_llm,
            supervisor=mock_supervisor,
            research_agent=mock_research_agent,
            web_agent=mock_web_agent,
            finalize_agent=mock_finalize_agent,
        ).compile()

        final_state = await graph.ainvoke(budget_limited_state)

        assert mock_research_agent.run.await_count == 1
        mock_finalize_agent.run.assert_awaited_once()
        assert final_state["current_node"] == "finalize"
        assert final_state["tool_budget"] == 0

    @pytest.mark.asyncio
    async def test_stream_custom_events_emitted_during_execution(
        self,
        mock_llm: MagicMock,
        mock_supervisor: MagicMock,
        mock_research_agent: MagicMock,
        mock_web_agent: MagicMock,
        mock_finalize_agent: MagicMock,
        initial_state: ResearchGraphState,
    ) -> None:
        """astream(stream_mode='custom') で進捗通知と FinalizeAgent からのストリームチャンクが配信されること。"""
        mock_supervisor.decide.side_effect = [
            SupervisorDecision(
                reasoning="Web検索を実行",
                next_route="web",
                instruction="検索指示",
            ),
            SupervisorDecision(
                reasoning="完了",
                next_route="direct",
                instruction="終了",
            ),
        ]
        mock_web_agent.run.return_value = {
            "events": [{"agent": "web", "summary": "Web結果"}],
            "agent_outputs": [AgentOutput(agent_type="web", content="Web結果")],
            "agent_type": "web",
            "current_node": "web_agent",
            "error": None,
        }

        graph = ResearchGraph(
            llm=mock_llm,
            supervisor=mock_supervisor,
            research_agent=mock_research_agent,
            web_agent=mock_web_agent,
            finalize_agent=mock_finalize_agent,
        ).compile()

        custom_chunks = [
            chunk
            async for chunk in graph.astream(initial_state, stream_mode="custom")
        ]

        contents = [c.get("content", "") for c in custom_chunks if c.get("kind") == "content"]
        finishes = [c for c in custom_chunks if c.get("kind") == "finish"]

        assert any("Web上の最新情報を検索しています" in text for text in contents)
        assert "最終的な統合回答です。" in contents
        assert len(finishes) == 1
