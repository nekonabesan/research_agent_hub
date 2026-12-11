"""
make test TEST_PATH=tests/unit/agent/series/test_finalize_agent.py
"""
from collections.abc import AsyncIterator
from unittest.mock import MagicMock

import pytest
from langchain_core.messages import AIMessageChunk

from research_agent.agents.series.finalize_agent import FinalizeAgent
from research_agent.models.agents.state import AgentOutput


async def _async_chunks(texts: list[str]) -> AsyncIterator[AIMessageChunk]:
    for t in texts:
        yield AIMessageChunk(content=t)


@pytest.mark.asyncio
async def test_finalize_agent_streams_and_aggregates_outputs() -> None:
    mock_llm = MagicMock()
    mock_llm.astream.return_value = _async_chunks(["最終", "回答", "です。"])

    agent = FinalizeAgent(llm=mock_llm)
    streamed_events: list[dict[str, object]] = []

    state = {
        "request": {"messages": [{"role": "user", "content": "要約して"}]},
        "agent_outputs": [
            AgentOutput(agent_type="web", content="Web調査結果", summary="Web要約"),
            AgentOutput(agent_type="research", content="論文調査結果", summary="論文要約"),
        ],
    }

    result = await agent.run(state, emit_stream=streamed_events.append)

    assert result["error"] is None
    assert result["current_node"] == "finalize"
    assert result["agent_outputs"][0].content == "最終回答です。"
    assert streamed_events == [
        {"kind": "content", "content": "最終"},
        {"kind": "content", "content": "回答"},
        {"kind": "content", "content": "です。"},
        {"kind": "finish", "content": "stop"},
    ]


@pytest.mark.asyncio
async def test_finalize_agent_handles_stream_exception() -> None:
    async def _failing_stream(_messages: object) -> AsyncIterator[AIMessageChunk]:
        raise RuntimeError("stream disconnected")
        yield AIMessageChunk(content="")  # pragma: no cover

    mock_llm = MagicMock()
    mock_llm.astream.side_effect = _failing_stream

    agent = FinalizeAgent(llm=mock_llm)
    result = await agent.run({"request": {}})

    assert result["error"] is not None
    assert result["error"]["code"] == "finalize_failed"


def test_finalize_prompt_separates_web_and_incomplete_research() -> None:
    agent = FinalizeAgent(llm=MagicMock())
    prompt = agent._build_prompt({
        "request": {},
        "agent_outputs": [
            AgentOutput(agent_type="web", content="Web検索は0件"),
            AgentOutput(
                agent_type="research",
                content="論文Aを発見。PDFダウンロード失敗。論文BはDocling 504。",
                metadata={"status": "incomplete", "reason": "step_limit"},
            ),
        ],
    })
    assert "### 学術論文調査の結果" in prompt
    assert "### Web検索の結果" in prompt
    assert "学術論文調査（未完了）" in prompt
    assert "論文Aを発見" in prompt
    assert "PDFダウンロード失敗" in prompt
    assert "Docling 504" in prompt
    assert "Web検索は0件" in prompt


@pytest.mark.asyncio
async def test_incomplete_research_notice_and_late_history_are_retained() -> None:
    mock_llm = MagicMock()
    mock_llm.astream.return_value = _async_chunks(["途中結果"])
    agent = FinalizeAgent(llm=mock_llm)
    events: list[dict[str, object]] = []
    state = {
        "request": {},
        "agent_outputs": [
            AgentOutput(agent_type="web", content="Web 0件"),
            AgentOutput(
                agent_type="research",
                content=("検索結果 " * 700) + "Docling 504",
                metadata={"status": "incomplete", "reason": "step_limit"},
            ),
        ],
    }
    assert "Docling 504" in agent._build_prompt(state)
    result = await agent.run(state, emit_stream=events.append)
    assert "ステップ上限により未完了" in result["agent_outputs"][0].content
    assert "ステップ上限により未完了" in events[0]["content"]
    assert "Docling 504" in result["agent_outputs"][0].content
    assert "Web調査の報告（論文PDFの取得件数ではありません）" in result["agent_outputs"][0].content
    assert result["agent_outputs"][0].metadata == {"status": "incomplete", "reason": "step_limit"}
    mock_llm.astream.assert_not_called()
    assert events[-1] == {"kind": "finish", "content": "stop"}
