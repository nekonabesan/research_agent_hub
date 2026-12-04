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


def _create_dummy_tool(name: str) -> MagicMock:
    """指定した名前を持つダミーのBaseToolモックを生成する。"""
    tool = MagicMock(spec=BaseTool)
    tool.name = name
    return tool


@pytest.fixture
def mock_llm() -> MagicMock:
    """LLMモック。"""
    return MagicMock(spec=BaseChatModel)


@pytest.fixture
def all_mcp_tools() -> list[MagicMock]:
    """MCPサーバーが公開している全9ツールのモック一覧。"""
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
    """テスト用の初期グラフ状態。"""
    return {
        "request": {"query": "LangGraphの最新リリース動向と実運用事例を調査して"},
        "instruction": "websearchで2025年〜2026年のLangGraph最新事例を検索してください",
        "events": [{"agent": "research", "summary": "事前の論文調査結果"}],
        "error": None,
        "agent_type": "supervisor",
        "current_node": "supervisor",
        "route": "web",
        "tool_budget": 2,
        "agent_outputs": [
            AgentOutput(agent_type="research", content="事前の論文調査結果")
        ],
    }


class TestWebAgent:
    """WebAgentクラスのユニットテスト。"""

    def test_filter_tools_extracts_only_websearch(
        self,
        mock_llm: MagicMock,
        all_mcp_tools: list[MagicMock],
    ) -> None:
        """全9ツールから許可された 'websearch' のみが抽出されること。"""
        agent = WebAgent(llm=mock_llm, mcp_url="http://mcp:9000/mcp")
        filtered = agent._filter_tools(all_mcp_tools)

        filtered_names = {tool.name for tool in filtered}
        assert filtered_names == ALLOWED_WEB_TOOLS
        assert filtered_names == {"websearch"}
        assert "openalex_hybrid_search" not in filtered_names
        assert "read_file" not in filtered_names

    @pytest.mark.asyncio
    @patch("research_agent.agents.web_agent.create_react_agent")
    @patch("research_agent.agents.web_agent.MultiServerMCPClient")
    async def test_run_executes_react_agent_and_updates_events_and_outputs(
        self,
        mock_mcp_client_cls: MagicMock,
        mock_create_react_agent: MagicMock,
        mock_llm: MagicMock,
        all_mcp_tools: list[MagicMock],
        base_state: ResearchGraphState,
    ) -> None:
        """正常系: Web検索を実行し、events と agent_outputs の両方に結果が追記されること。"""
        mock_client_instance = MagicMock()
        mock_client_instance.get_tools = AsyncMock(return_value=all_mcp_tools)
        mock_mcp_client_cls.return_value = mock_client_instance

        mock_react_graph = MagicMock()
        mock_react_graph.ainvoke = AsyncMock(
            return_value={
                "messages": [
                    HumanMessage(content="prompt"),
                    AIMessage(content="Web検索結果: LangGraphの最新事例を確認しました。"),
                ]
            }
        )
        mock_create_react_agent.return_value = mock_react_graph

        web_agent = WebAgent(llm=mock_llm, mcp_url="http://mcp:9000/mcp")
        result = await web_agent.run(base_state)

        # 検証: State更新内容
        assert result["agent_type"] == "web"
        assert result["current_node"] == "web_agent"
        assert result["error"] is None

        # events の検証
        assert len(result["events"]) == 2
        assert result["events"][0] == {"agent": "research", "summary": "事前の論文調査結果"}
        assert result["events"][1] == {
            "agent": "web",
            "summary": "Web検索結果: LangGraphの最新事例を確認しました。",
        }

        # agent_outputs の検証
        assert len(result["agent_outputs"]) == 2
        assert result["agent_outputs"][0] == AgentOutput(
            agent_type="research", content="事前の論文調査結果"
        )
        assert result["agent_outputs"][1] == AgentOutput(
            agent_type="web",
            content="Web検索結果: LangGraphの最新事例を確認しました。",
        )

        # create_react_agent に websearch のみが渡されていること
        passed_tools = mock_create_react_agent.call_args.kwargs["tools"]
        assert {t.name for t in passed_tools} == {"websearch"}

        # プロンプトにSupervisor指示と過去の agent_outputs が含まれ、recursion_limit=8 であること
        invoke_args, invoke_kwargs = mock_react_graph.ainvoke.call_args
        sent_prompt = invoke_args[0]["messages"][0].content
        assert "websearchで2025年〜2026年のLangGraph最新事例を検索してください" in sent_prompt
        assert "[research] 事前の論文調査結果" in sent_prompt
        assert invoke_kwargs["config"]["recursion_limit"] == 8

    @pytest.mark.asyncio
    @patch("research_agent.agents.web_agent.MultiServerMCPClient")
    async def test_run_returns_error_when_websearch_tool_missing(
        self,
        mock_mcp_client_cls: MagicMock,
        mock_llm: MagicMock,
        base_state: ResearchGraphState,
    ) -> None:
        """異常系: MCPサーバーから websearch が取得できなかった場合にエラー状態を返すこと。"""
        mock_client_instance = MagicMock()
        mock_client_instance.get_tools = AsyncMock(
            return_value=[_create_dummy_tool("health"), _create_dummy_tool("openalex_hybrid_search")]
        )
        mock_mcp_client_cls.return_value = mock_client_instance

        web_agent = WebAgent(llm=mock_llm, mcp_url="http://mcp:9000/mcp")
        result = await web_agent.run(base_state)

        assert result["agent_type"] == "web"
        assert result["current_node"] == "web_agent"
        assert result["error"] is not None
        assert result["error"]["code"] == "web_agent_failed"
        assert "有効なWeb検索ツールがMCPサーバーから取得できませんでした" in result["error"]["message"]

    @pytest.mark.asyncio
    @patch("research_agent.agents.web_agent.MultiServerMCPClient")
    async def test_run_handles_mcp_connection_error(
        self,
        mock_mcp_client_cls: MagicMock,
        mock_llm: MagicMock,
        base_state: ResearchGraphState,
    ) -> None:
        """異常系: MCPサーバー接続時に例外が発生した場合、GraphError形式を返すこと。"""
        mock_client_instance = MagicMock()
        mock_client_instance.get_tools = AsyncMock(
            side_effect=ConnectionError("MCP server unreachable")
        )
        mock_mcp_client_cls.return_value = mock_client_instance

        web_agent = WebAgent(llm=mock_llm, mcp_url="http://mcp:9000/mcp")
        result = await web_agent.run(base_state)

        assert result["error"] is not None
        assert result["error"]["code"] == "web_agent_failed"
        assert "MCP server unreachable" in result["error"]["message"]
        assert result["error"]["retryable"] is True
