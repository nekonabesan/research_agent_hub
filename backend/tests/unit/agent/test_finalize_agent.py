"""
make test TEST_PATH=tests/unit/agent/test_finalize_agent.py
"""
from collections.abc import AsyncIterator
from unittest.mock import MagicMock

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessageChunk

from research_agent.agents.finalize_agent import FinalizeAgent
from research_agent.models.agents.state import AgentOutput, ResearchGraphState


async def _mock_llm_stream(chunks: list[str]) -> AsyncIterator[AIMessageChunk]:
    for text in chunks:
        yield AIMessageChunk(content=text)


@pytest.fixture
def mock_llm() -> MagicMock:
    llm = MagicMock(spec=BaseChatModel)
    llm.astream.return_value = _mock_llm_stream(["統合された", "最終回答です。"])
    return llm


@pytest.fixture
def state_with_outputs() -> ResearchGraphState:
    return {
        "request": {"query": "ヒューマノイドのMPC制御を教えて"},
        "events": [
            {"agent": "research", "summary": "論文Aの結果"},
            {"agent": "research", "summary": "論文Bの結果"},
        ],
        "error": None,
        "agent_type": "supervisor",
        "current_node": "supervisor",
        "route": "direct",
        "tool_budget": 1,
        "agent_outputs": [
            AgentOutput(agent_type="research", content="論文Aの結果"),
            AgentOutput(agent_type="research", content="論文Bの結果"),
        ],
    }


class TestFinalizeAgent:
    """FinalizeAgentクラスのユニットテスト。"""

    @pytest.mark.asyncio
    async def test_run_returns_only_finalize_delta_and_streams(
        self,
        mock_llm: MagicMock,
        state_with_outputs: ResearchGraphState,
    ) -> None:
        emitted: list[dict[str, object]] = []
        agent = FinalizeAgent(llm=mock_llm)

        result = await agent.run(state_with_outputs, emit_stream=emitted.append)

        assert result["agent_type"] == "finalize"
        assert result["current_node"] == "finalize"
        assert result["error"] is None

        # Reducer結合を前提に自身の1件のみを返すこと
        assert result["events"] == [{"agent": "finalize", "summary": "統合された最終回答です。"}]
        assert result["agent_outputs"] == [
            AgentOutput(agent_type="finalize", content="統合された最終回答です。")
        ]
        assert emitted == [
            {"kind": "content", "content": "統合された"},
            {"kind": "content", "content": "最終回答です。"},
            {"kind": "finish", "content": "stop"},
        ]
