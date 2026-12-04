"""
make test TEST_PATH=tests/unit/agent/test_supervisor.py
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from research_agent.agents.supervisor import SubTask, Supervisor, SupervisorDecision
from research_agent.models.agents.state import AgentOutput, ResearchGraphState


@pytest.fixture
def mock_llm() -> MagicMock:
    """構造化出力（with_structured_output）に対応したLLMモック。"""
    llm = MagicMock(spec=BaseChatModel)
    structured_runnable = MagicMock()
    structured_runnable.ainvoke = AsyncMock()
    llm.with_structured_output.return_value = structured_runnable
    return llm


@pytest.fixture
def base_state() -> ResearchGraphState:
    """テスト用の初期グラフ状態。"""
    return {
        "request": {"query": "ヒューマノイドのNMPC制御論文を複数比較して"},
        "events": [],
        "error": None,
        "agent_type": "supervisor",
        "current_node": "start",
        "route": "direct",
        "tool_budget": 5,
        "agent_outputs": [],
    }


class TestSupervisor:
    """並列スポーン対応 Supervisor クラスのユニットテスト。"""

    @pytest.mark.asyncio
    async def test_decide_returns_multiple_subtasks(
        self,
        mock_llm: MagicMock,
        base_state: ResearchGraphState,
    ) -> None:
        """複数の論文読解タスクを並列スポーン用の SubTask リストとして返せること。"""
        expected_decision = SupervisorDecision(
            reasoning="候補論文が2本見つかったため、論文ごとに個別エージェントを並列起動する",
            tasks=[
                SubTask(route="research", instruction="arXiv:2407.10789 の数式とADMM手法を抽出する"),
                SubTask(route="research", instruction="arXiv:2309.06586 のWhole-Body MPC手法を抽出する"),
            ],
        )
        mock_llm.with_structured_output.return_value.ainvoke.return_value = expected_decision

        supervisor = Supervisor(llm=mock_llm)
        decision = await supervisor.decide(base_state)

        assert len(decision.tasks) == 2
        assert decision.tasks[0].route == "research"
        assert "2407.10789" in decision.tasks[0].instruction
        assert "2309.06586" in decision.tasks[1].instruction

    @pytest.mark.asyncio
    async def test_decide_includes_agent_outputs_and_error_in_context(
        self,
        mock_llm: MagicMock,
        base_state: ResearchGraphState,
    ) -> None:
        """過去の agent_outputs と直前の error がプロンプト文脈に含まれてLLMへ渡されること。"""
        state_with_history: ResearchGraphState = {
            **base_state,
            "agent_outputs": [
                AgentOutput(agent_type="research", content="論文Aの要旨とURLを取得済み")
            ],
            "error": {
                "code": "timeout",
                "message": "arXiv PDF fetch timeout",
                "status": 504,
                "retryable": True,
            },
        }
        expected_decision = SupervisorDecision(
            reasoning="PDF取得がタイムアウトしたためWeb検索で代替情報を収集する",
            tasks=[SubTask(route="web", instruction="MIT Humanoid NMPC ADMM の解説記事を検索")],
        )
        mock_llm.with_structured_output.return_value.ainvoke.return_value = expected_decision

        supervisor = Supervisor(llm=mock_llm)
        decision = await supervisor.decide(state_with_history)

        assert len(decision.tasks) == 1
        assert decision.tasks[0].route == "web"

        called_messages = mock_llm.with_structured_output.return_value.ainvoke.call_args[0][0]
        assert isinstance(called_messages[0], SystemMessage)
        assert isinstance(called_messages[1], HumanMessage)
        assert "論文Aの要旨とURLを取得済み" in called_messages[1].content
        assert "arXiv PDF fetch timeout" in called_messages[1].content

    @pytest.mark.asyncio
    async def test_decide_fallback_to_empty_tasks_on_exception(
        self,
        mock_llm: MagicMock,
        base_state: ResearchGraphState,
    ) -> None:
        """LLMの推論やパースで例外が発生した場合、安全に tasks=[] へフォールバックすること。"""
        mock_llm.with_structured_output.return_value.ainvoke.side_effect = RuntimeError(
            "Local LLM connection refused"
        )

        supervisor = Supervisor(llm=mock_llm)
        decision = await supervisor.decide(base_state)

        assert decision.tasks == []
        assert "失敗" in decision.reasoning

    @pytest.mark.asyncio
    async def test_decide_fallback_parser_when_native_structured_output_unsupported(
        self,
        base_state: ResearchGraphState,
    ) -> None:
        """with_structured_output が未対応でも PydanticOutputParser 経由でパースできること。"""
        llm = MagicMock(spec=BaseChatModel)
        llm.with_structured_output.side_effect = NotImplementedError("json_mode not supported")
        llm.ainvoke = AsyncMock(
            return_value=AIMessage(
                content=(
                    '{"reasoning": "十分な情報が揃ったため完了とする", "tasks": []}'
                )
            )
        )

        supervisor = Supervisor(llm=llm)
        decision = await supervisor.decide(base_state)

        assert decision.tasks == []
        assert decision.reasoning == "十分な情報が揃ったため完了とする"
