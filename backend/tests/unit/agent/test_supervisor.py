"""
make test TEST_PATH=tests/unit/agent/test_supervisor.py
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from research_agent.agents.supervisor import Supervisor, SupervisorDecision
from research_agent.models.agents.state import ResearchGraphState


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
        "request": {"query": "最新のLLMマルチエージェント論文を調査して"},
        "events": [],
        "error": None,
        "route": "direct",
        "agent_type": "supervisor",
        "current_node": "start",
    }


class TestSupervisor:
    """Supervisorクラスのユニットテスト。"""

    @pytest.mark.asyncio
    async def test_decide_routes_to_research(
        self,
        mock_llm: MagicMock,
        base_state: ResearchGraphState,
    ) -> None:
        """学術調査が必要なリクエストに対して 'research' を返すこと。"""
        expected_decision = SupervisorDecision(
            reasoning="学術論文の調査が求められているため",
            next_route="research",
            instruction="arXivから最新のLLMマルチエージェント論文を検索する",
        )
        mock_llm.with_structured_output.return_value.ainvoke.return_value = expected_decision

        supervisor = Supervisor(llm=mock_llm)
        decision = await supervisor.decide(base_state)

        assert decision == expected_decision
        assert decision.next_route == "research"
        mock_llm.with_structured_output.return_value.ainvoke.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_decide_routes_to_web_when_research_is_insufficient(
        self,
        mock_llm: MagicMock,
        base_state: ResearchGraphState,
    ) -> None:
        """既存の調査結果（events）を踏まえて追加の 'web' 調査を選択できること。"""
        state_with_events: ResearchGraphState = {
            **base_state,
            "events": [{"source": "research", "summary": "2024年の基礎論文のみ発見"}],
        }
        expected_decision = SupervisorDecision(
            reasoning="最新の実装トレンドはWeb検索で補完する必要があるため",
            next_route="web",
            instruction="2025年〜2026年のLangGraphマルチエージェント最新事例を検索する",
        )
        mock_llm.with_structured_output.return_value.ainvoke.return_value = expected_decision

        supervisor = Supervisor(llm=mock_llm)
        decision = await supervisor.decide(state_with_events)

        assert decision.next_route == "web"

        # LLMに渡されたプロンプトに過去のeventsが含まれていることを検証
        called_messages = mock_llm.with_structured_output.return_value.ainvoke.call_args[0][0]
        assert isinstance(called_messages[0], SystemMessage)
        assert isinstance(called_messages[1], HumanMessage)
        assert "2024年の基礎論文のみ発見" in called_messages[1].content

    @pytest.mark.asyncio
    async def test_decide_includes_error_context(
        self,
        mock_llm: MagicMock,
        base_state: ResearchGraphState,
    ) -> None:
        """直前のエラー情報がプロンプト文脈に含まれてLLMへ渡されること。"""
        state_with_error: ResearchGraphState = {
            **base_state,
            "error": {
                "code": "timeout",
                "message": "arXiv API timeout",
                "status": 504,
                "retryable": True,
            },
        }
        expected_decision = SupervisorDecision(
            reasoning="論文APIがタイムアウトしたためWeb検索で代替する",
            next_route="web",
            instruction="Web検索で関連論文の情報を取得する",
        )
        mock_llm.with_structured_output.return_value.ainvoke.return_value = expected_decision

        supervisor = Supervisor(llm=mock_llm)
        decision = await supervisor.decide(state_with_error)

        assert decision.next_route == "web"
        called_messages = mock_llm.with_structured_output.return_value.ainvoke.call_args[0][0]
        assert "arXiv API timeout" in called_messages[1].content

    @pytest.mark.asyncio
    async def test_decide_fallback_to_direct_on_exception(
        self,
        mock_llm: MagicMock,
        base_state: ResearchGraphState,
    ) -> None:
        """LLMの推論やパースで例外が発生した場合、安全に 'direct' へフォールバックすること。"""
        mock_llm.with_structured_output.return_value.ainvoke.side_effect = RuntimeError(
            "Local LLM connection refused"
        )

        supervisor = Supervisor(llm=mock_llm)
        decision = await supervisor.decide(base_state)

        assert decision.next_route == "direct"
        assert "エラー" in decision.instruction

    @pytest.mark.asyncio
    async def test_decide_fallback_parser_when_native_structured_output_unsupported(
        self,
        base_state: ResearchGraphState,
    ) -> None:
        """with_structured_output が未対応のモデルでも PydanticOutputParser 経由でパースできること。"""
        llm = MagicMock(spec=BaseChatModel)
        llm.with_structured_output.side_effect = NotImplementedError("json_mode not supported")
        llm.ainvoke = AsyncMock(
            return_value=AIMessage(
                content=(
                    '{"reasoning": "一般的な質問のため直接回答可能", '
                    '"next_route": "direct", '
                    '"instruction": "直接回答を生成する"}'
                )
            )
        )

        supervisor = Supervisor(llm=llm)
        decision = await supervisor.decide(base_state)

        assert decision.next_route == "direct"
        assert decision.reasoning == "一般的な質問のため直接回答可能"
        llm.ainvoke.assert_awaited_once()
