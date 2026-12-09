"""
make test TEST_PATH=tests/unit/agent/test_web_agent.py
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool

from research_agent.agents.web_agent import ALLOWED_WEB_TOOLS, WebAgent
from research_agent.models.agents.state import AgentOutput, ResearchGraphState
from research_agent.agents.output_parser import parse_agent_response


def _create_dummy_tool(name: str) -> MagicMock:
    tool = MagicMock(spec=BaseTool)
    tool.name = name
    return tool


@pytest.fixture
def mock_llm() -> MagicMock:
    return MagicMock(spec=BaseChatModel)


@pytest.fixture
def all_mcp_tools() -> list[MagicMock]:
    tool_names = [
        "health",
        "list_files",
        "read_file",
        "websearch",
        "openalex_search",
        "openalex_hybrid_search",
        "get_pdf",
        "list_container_files",
        "read_container_file",
    ]
    return [_create_dummy_tool(name) for name in tool_names]


@pytest.fixture
def base_state() -> ResearchGraphState:
    return {
        "request": {"query": "LangGraphの最新リリース動向を調査して"},
        "instruction": "websearchでLangGraph Send APIの事例を検索してください",
        "events": [{"agent": "research", "summary": "事前の論文調査結果"}],
        "error": None,
        "agent_type": "supervisor",
        "current_node": "supervisor",
        "route": "web",
        "tool_budget": 2,
        "agent_outputs": [AgentOutput(agent_type="research", content="事前の論文調査結果")],
    }


class TestWebAgent:
    """WebAgentクラスのユニットテスト。"""

    def test_filter_tools_extracts_only_websearch(
        self,
        mock_llm: MagicMock,
        all_mcp_tools: list[MagicMock],
    ) -> None:
        agent = WebAgent(llm=mock_llm, mcp_url="http://mcp:9000/mcp")
        filtered = agent._filter_tools(all_mcp_tools)
        assert {tool.name for tool in filtered} == ALLOWED_WEB_TOOLS

    @pytest.mark.asyncio
    @patch("research_agent.agents.web_agent.create_react_agent")
    @patch("research_agent.agents.web_agent.MultiServerMCPClient")
    async def test_run_returns_only_own_delta_for_reducer(
        self,
        mock_mcp_client_cls: MagicMock,
        mock_create_react_agent: MagicMock,
        mock_llm: MagicMock,
        all_mcp_tools: list[MagicMock],
        base_state: ResearchGraphState,
    ) -> None:
        """正常系: Reducer結合を前提に、自身のWeb検索結果1件のみを返すこと。"""
        mock_client_instance = MagicMock()
        mock_client_instance.get_tools = AsyncMock(return_value=all_mcp_tools)
        mock_mcp_client_cls.return_value = mock_client_instance
        raw_content = "Web検索結果: LangGraph Send APIの事例を確認しました。"
        summary, content = parse_agent_response(raw_content)
        mock_react_graph = MagicMock()
        mock_react_graph.ainvoke = AsyncMock(
            return_value={
                "messages": [
                    HumanMessage(content="prompt"),
                    AIMessage(content=raw_content),
                ]
            }
        )
        mock_create_react_agent.return_value = mock_react_graph

        web_agent = WebAgent(llm=mock_llm, mcp_url="http://mcp:9000/mcp")
        result = await web_agent.run(base_state)

        assert result["agent_type"] == "web"
        assert result["current_node"] == "web_agent"
        assert result["error"] is None

        # 既存履歴を複製せず、自身の出力1件だけを返すことを検証
        assert result["events"] == [
            {
                "agent": "web",
                "summary": summary
            }
        ]
        # agent_outputsも自身の出力1件だけを返すことを検証
        assert result["agent_outputs"] == [
            AgentOutput(
                agent_type="web",
                content=content,
                summary=summary,
            )
        ]
