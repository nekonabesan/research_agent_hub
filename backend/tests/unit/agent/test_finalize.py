"""
make test TEST_PATH=tests/unit/agent/test_finalize.py
"""
import pytest

from research_agent.agents.finalize import FinalizeNode
from research_agent.models.agents.state import (
    AgentOutput,
    ResearchGraphState,
)


@pytest.mark.asyncio
async def test_finalize_node_appends_content_and_finish_event() -> None:

    node = FinalizeNode()

    state: ResearchGraphState = {
        "request": {},
        "events": [],
        "error": None,
        "agent_type": "finalize",
        "current_node": "research_agent",
        "route": "research",
        "tool_budget": 10,
        "agent_outputs": [
            AgentOutput(
                agent_type="research",
                content="paper summary",
            ),
            AgentOutput(
                agent_type="web",
                content="web summary",
            ),
        ],
    }

    result = await node(state)

    assert result["current_node"] == "finalize"

    assert result["events"][0]["kind"] == "content"

    assert (
        result["events"][0]["content"]
        == "paper summary\n\nweb summary"
    )

    assert result["events"][1]["kind"] == "finish"

    assert result["events"][1]["content"] == "stop"


@pytest.mark.asyncio
async def test_finalize_node_skips_empty_content() -> None:

    node = FinalizeNode()

    state: ResearchGraphState = {
        "request": {},
        "events": [],
        "error": None,
        "agent_type": "finalize",
        "current_node": "research_agent",
        "route": "research",
        "tool_budget": 10,
        "agent_outputs": [
            AgentOutput(
                agent_type="research",
                content="",
            ),
            AgentOutput(
                agent_type="web",
                content="   ",
            ),
        ],
    }

    result = await node(state)

    assert len(result["events"]) == 1

    assert result["events"][0]["kind"] == "finish"

    assert result["events"][0]["content"] == "stop"


@pytest.mark.asyncio
async def test_finalize_node_preserves_existing_events() -> None:

    node = FinalizeNode()

    state: ResearchGraphState = {
        "request": {},
        "events": [
            {
                "kind": "content",
                "content": "previous",
                "calls": [],
                "usage": None,
            }
        ],
        "error": None,
        "agent_type": "finalize",
        "current_node": "research_agent",
        "route": "research",
        "tool_budget": 10,
        "agent_outputs": [
            AgentOutput(
                agent_type="research",
                content="new content",
            )
        ],
    }

    result = await node(state)

    assert len(result["events"]) == 3

    assert result["events"][0]["content"] == "previous"

    assert result["events"][1]["content"] == "new content"

    assert result["events"][2]["kind"] == "finish"


@pytest.mark.asyncio
async def test_finalize_node_handles_empty_agent_outputs() -> None:

    node = FinalizeNode()

    state: ResearchGraphState = {
        "request": {},
        "events": [],
        "error": None,
        "agent_type": "finalize",
        "current_node": "research_agent",
        "route": "research",
        "tool_budget": 10,
        "agent_outputs": [],
    }

    result = await node(state)

    assert len(result["events"]) == 1

    assert result["events"][0]["kind"] == "finish"

    assert result["events"][0]["content"] == "stop"
