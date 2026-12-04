"""
make test TEST_PATH=tests/unit/agent/test_finalize_agent.py
"""
from collections.abc import AsyncIterator
from unittest.mock import MagicMock

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessageChunk, HumanMessage, SystemMessage

from research_agent.agents.finalize_agent import FinalizeAgent
from research_agent.models.agents.state import AgentOutput, ResearchGraphState


async def _mock_llm_stream(chunks: list[str]) -> AsyncIterator[AIMessageChunk]:
    """llm.astream のストリーミングチャンクをシミュレートする。"""
    for text in chunks:
        yield AIMessageChunk(content=text)


@pytest.fixture
def mock_llm() -> MagicMock:
    """ストリーミング応答を返すLLMモック。"""
    llm = MagicMock(spec=BaseChatModel)
    llm.astream.return_value = _mock_llm_stream(["統合された", "最終回答", "です。"])
    return llm


@pytest.fixture
def state_with_outputs() -> ResearchGraphState:
    """複数のエージェント調査結果を含むグラフ状態。"""
    return {
        "request": {"query": "ヒューマノイドのMPC制御と最新トレンドを教えて"},
        "events": [
            {"agent": "research", "summary": "論文: ADMMを用いた高速NMPC手法"},
            {"agent": "web", "summary": "Web: 2026年のMIT Humanoid実機デモ事例"},
        ],
        "error": None,
        "agent_type": "supervisor",
        "current_node": "supervisor",
        "route": "direct",
        "tool_budget": 1,
        "agent_outputs": [
            AgentOutput(agent_type="research", content="論文: ADMMを用いた高速NMPC手法"),
            AgentOutput(agent_type="web", content="Web: 2026年のMIT Humanoid実機デモ事例"),
        ],
    }


class TestFinalizeAgent:
    """FinalizeAgentクラスのユニットテスト。"""

    @pytest.mark.asyncio
    async def test_run_synthesizes_agent_outputs_and_emits_stream(
        self,
        mock_llm: MagicMock,
        state_with_outputs: ResearchGraphState,
    ) -> None:
        """正常系: 複数の agent_outputs を統合して最終回答を生成し、ストリーム配信とState更新を行うこと。"""
        emitted_chunks: list[dict[str, object]] = []
        agent = FinalizeAgent(llm=mock_llm)

        result = await agent.run(
            state_with_outputs,
            emit_stream=emitted_chunks.append,
        )

        # 検証: State更新内容
        assert result["agent_type"] == "finalize"
        assert result["current_node"] == "finalize"
        assert result["error"] is None

        # events と agent_outputs に最終回答が追記されていること
        assert len(result["events"]) == 3
        assert result["events"][-1] == {
            "agent": "finalize",
            "summary": "統合された最終回答です。",
        }
        assert len(result["agent_outputs"]) == 3
        assert result["agent_outputs"][-1] == AgentOutput(
            agent_type="finalize",
            content="統合された最終回答です。",
        )

        # 検証: ストリームライターへチャンクと finish が送出されたこと
        assert emitted_chunks == [
            {"kind": "content", "content": "統合された"},
            {"kind": "content", "content": "最終回答"},
            {"kind": "content", "content": "です。"},
            {"kind": "finish", "content": "stop"},
        ]

        # 検証: プロンプトにすべての agent_outputs の内容が含まれていること
        called_messages = mock_llm.astream.call_args[0][0]
        assert isinstance(called_messages[0], SystemMessage)
        assert isinstance(called_messages[1], HumanMessage)
        assert "ADMMを用いた高速NMPC手法" in called_messages[1].content
        assert "2026年のMIT Humanoid実機デモ事例" in called_messages[1].content

    @pytest.mark.asyncio
    async def test_run_direct_mode_without_agent_outputs(
        self,
        mock_llm: MagicMock,
    ) -> None:
        """直接回答ルート（agent_outputsが空）でも正常に回答生成できること。"""
        direct_state: ResearchGraphState = {
            "request": {"query": "こんにちは"},
            "events": [],
            "error": None,
            "agent_type": "supervisor",
            "current_node": "supervisor",
            "route": "direct",
            "tool_budget": 3,
            "agent_outputs": [],
        }

        agent = FinalizeAgent(llm=mock_llm)
        result = await agent.run(direct_state)

        assert result["agent_type"] == "finalize"
        assert len(result["agent_outputs"]) == 1
        assert result["agent_outputs"][0].content == "統合された最終回答です。"

        called_messages = mock_llm.astream.call_args[0][0]
        assert "直接回答モード" in called_messages[1].content

    @pytest.mark.asyncio
    async def test_run_handles_llm_stream_exception(
        self,
        state_with_outputs: ResearchGraphState,
    ) -> None:
        """異常系: LLMのストリーミング中に例外が発生した場合、finalize_failed エラー状態を返すこと。"""

        async def _broken_stream(messages: object) -> AsyncIterator[AIMessageChunk]:
            raise RuntimeError("LLM connection dropped")
            yield AIMessageChunk(content="")  # pragma: no cover

        broken_llm = MagicMock(spec=BaseChatModel)
        broken_llm.astream.side_effect = _broken_stream

        agent = FinalizeAgent(llm=broken_llm)
        result = await agent.run(state_with_outputs)

        assert result["agent_type"] == "finalize"
        assert result["current_node"] == "finalize"
        assert result["error"] is not None
        assert result["error"]["code"] == "finalize_failed"
        assert "LLM connection dropped" in result["error"]["message"]
        assert result["error"]["retryable"] is True
