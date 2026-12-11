
"""
make test TEST_PATH=tests/unit/agent/series/test_supervisor.py
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage

from research_agent.agents.series.supervisor import (
    SubTask,
    Supervisor,
    SupervisorDecision,
    extract_clean_conversation,
    load_system_prompt,
)
from research_agent.models.agents.state import AgentOutput


def test_load_system_prompt_reads_supervisor_md() -> None:
    prompt = load_system_prompt("supervisor.md")
    assert isinstance(prompt, str)
    assert len(prompt) > 0


def test_load_system_prompt_missing_file() -> None:
    with pytest.raises(FileNotFoundError):
        load_system_prompt("non_existent_prompt.md")


def test_extract_clean_conversation_filters_tools_and_limits_history() -> None:
    request = {
        "model": "qwen3.8-flash",
        "tools": [{"type": "function", "function": {"name": "huge_schema_tool"}}],
        "messages": [
            {"role": "user", "content": f"msg-{i}"} for i in range(10)
        ],
    }
    cleaned = extract_clean_conversation(request)
    assert "huge_schema_tool" not in cleaned
    assert "msg-0" not in cleaned
    assert "msg-9" in cleaned


@pytest.mark.asyncio
async def test_supervisor_decide_structured_success() -> None:
    expected = SupervisorDecision(
        tasks=[
            SubTask(route="web", instruction="Search Python asyncio TaskGroup"),
            SubTask(route="research", instruction="Search MPC legged robots"),
        ]
    )
    mock_structured = MagicMock()
    mock_structured.ainvoke = AsyncMock(return_value=expected)

    mock_llm = MagicMock()
    mock_llm.with_structured_output.return_value = mock_structured

    supervisor = Supervisor(llm=mock_llm)
    decision = await supervisor.decide(
        {"request": {"messages": [{"role": "user", "content": "比較して"}]}}
    )

    assert len(decision.tasks) == 2
    assert decision.tasks[0].route == "web"
    assert decision.tasks[1].route == "research"


@pytest.mark.asyncio
async def test_supervisor_decide_fallback_to_parser_and_error_handling() -> None:
    mock_llm = MagicMock()
    mock_llm.with_structured_output.side_effect = NotImplementedError("no structured output")
    mock_llm.ainvoke = AsyncMock(
        return_value=AIMessage(
            content='{"tasks": [{"route": "web", "instruction": "test query"}]}'
        )
    )

    supervisor = Supervisor(llm=mock_llm)
    decision = await supervisor.decide(
        {
            "request": {"messages": [{"role": "user", "content": "test"}]},
            "agent_outputs": [AgentOutput(agent_type="web", content="c", summary="s")],
        }
    )
    assert len(decision.tasks) == 1
    assert decision.tasks[0].instruction == "test query"

    # パース不能なJSON時は安全に空リストへフォールバック
    mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content="invalid json"))
    fallback_decision = await supervisor.decide({"request": {}})
    assert fallback_decision.tasks == []
