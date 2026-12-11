"""
make test TEST_PATH=tests/unit/agent/series/test_web_agent.py
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage
from langchain_core.tools.structured import StructuredTool

from research_agent.agents.series.web_agent import MAX_WEB_SEARCH_CHARS, WebAgent


def _make_dummy_web_tool(long_output: str = "search result") -> StructuredTool:
    async def _search(query: str) -> str:
        return long_output

    return StructuredTool.from_function(
        coroutine=_search,
        name="websearch",
        description="Search the web",
    )


def test_web_agent_filters_and_bounds_tool_output() -> None:
    mock_llm = MagicMock()
    agent = WebAgent(llm=mock_llm)

    huge_text = "A" * (MAX_WEB_SEARCH_CHARS + 500)
    web_tool = _make_dummy_web_tool(huge_text)
    other_tool = StructuredTool.from_function(
        coroutine=AsyncMock(return_value="ignored"),
        name="other_tool",
        description="Not allowed",
    )

    filtered = agent._filter_tools([web_tool, other_tool])
    assert len(filtered) == 1
    assert filtered[0].name == "websearch"


@pytest.mark.asyncio
async def test_web_tool_wrapper_truncates_output() -> None:
    mock_llm = MagicMock()
    agent = WebAgent(llm=mock_llm)
    huge_text = "X" * (MAX_WEB_SEARCH_CHARS + 300)
    wrapped = agent._wrap_web_tool(_make_dummy_web_tool(huge_text))

    result = await wrapped.ainvoke({"query": "python"})
    assert len(result) < len(huge_text)
    assert "省略" in result


@pytest.mark.asyncio
async def test_web_agent_run_consumes_first_pending_task() -> None:
    mock_llm = MagicMock()
    agent = WebAgent(llm=mock_llm)
    agent._cached_tools = [_make_dummy_web_tool()]

    mock_react = MagicMock()
    mock_react.ainvoke = AsyncMock(
        return_value={
            "messages": [
                AIMessage(
                    content="<summary>TaskGroup要約</summary><content>- 構造化並行処理</content>"
                )
            ]
        }
    )

    state = {
        "request": {"messages": [{"role": "user", "content": "比較して"}]},
        "pending_tasks": [
            {"route": "web", "instruction": "Task 1: TaskGroup"},
            {"route": "web", "instruction": "Task 2: contextvars"},
        ],
    }

    with patch(
        "research_agent.agents.series.web_agent.create_react_agent",
        return_value=mock_react,
    ):
        output = await agent.run(state)

    assert output["error"] is None
    assert output["current_node"] == "web_agent"
    assert len(output["agent_outputs"]) == 1
    assert output["agent_outputs"][0].summary == "TaskGroup要約"
    # 先頭1件を消費し、残り1件だけが pending_tasks に残ること
    assert output["pending_tasks"] == [{"route": "web", "instruction": "Task 2: contextvars"}]


@pytest.mark.asyncio
async def test_web_agent_run_handles_error_and_advances_queue() -> None:
    mock_llm = MagicMock()
    agent = WebAgent(llm=mock_llm)
    agent._cached_tools = [_make_dummy_web_tool()]

    with patch(
        "research_agent.agents.series.web_agent.create_react_agent",
        side_effect=RuntimeError("boom"),
    ):
        output = await agent.run(
            {
                "request": {},
                "pending_tasks": [
                    {"route": "web", "instruction": "T1"},
                    {"route": "web", "instruction": "T2"},
                ],
            }
        )

    assert output["error"] is not None
    assert output["error"]["code"] == "web_agent_failed"
    assert output["pending_tasks"] == [{"route": "web", "instruction": "T2"}]
