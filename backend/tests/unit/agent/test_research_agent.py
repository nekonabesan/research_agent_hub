"""
make test TEST_PATH=tests/unit/agent/test_research_agent.py
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool

from research_agent.agents.research_agent import (
    ALLOWED_RESEARCH_TOOLS,
    ResearchAgent,
)
from research_agent.models.agents.state import ResearchGraphState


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
        "request": {"query": "マルチエージェントの協調制御に関する最新研究"},
        "instruction": "openalex_hybrid_searchで論文を検索し、重要論文の要約を作成してください",
        "events": [{"agent": "web", "summary": "事前のWeb調査結果"}],
        "error": None,
        "route": "research",
        "agent_type": "supervisor",
        "current_node": "supervisor",
    }


class TestResearchAgent:
    """ResearchAgentクラスのユニットテスト。"""

    def test_filter_tools_extracts_only_allowed_tools(
        self,
        mock_llm: MagicMock,
        all_mcp_tools: list[MagicMock],
    ) -> None:
        """全9ツールから許可された4つの学術調査ツールのみが抽出されること。"""
        agent = ResearchAgent(llm=mock_llm, mcp_url="http://mcp:9000/mcp")
        filtered = agent._filter_tools(all_mcp_tools)

        filtered_names = {tool.name for tool in filtered}
        assert filtered_names == ALLOWED_RESEARCH_TOOLS
        assert "websearch" not in filtered_names
        assert "openalex_search" not in filtered_names
        assert "read_file" not in filtered_names

    @pytest.mark.asyncio
    @patch("research_agent.agents.research_agent.create_react_agent")
    @patch("research_agent.agents.research_agent.MultiServerMCPClient")
    async def test_run_executes_react_agent_and_appends_event(
        self,
        mock_mcp_client_cls: MagicMock,
        mock_create_react_agent: MagicMock,
        mock_llm: MagicMock,
        all_mcp_tools: list[MagicMock],
        base_state: ResearchGraphState,
    ) -> None:
        """正常系: MCPツールを取得してReActエージェントを実行し、既存のeventsに結果が追記されること。"""
        # 1. MultiServerMCPClient の async with コンテキストをモック化
        mock_client_instance = MagicMock()
        mock_client_instance.get_tools = AsyncMock(return_value=all_mcp_tools)
        mock_mcp_client_cls.return_value.__aenter__ = AsyncMock(
            return_value=mock_client_instance
        )
        mock_mcp_client_cls.return_value.__aexit__ = AsyncMock(return_value=None)

        # 2. create_react_agent が返すコンパイル済みグラフの ainvoke をモック化
        mock_react_graph = MagicMock()
        mock_react_graph.ainvoke = AsyncMock(
            return_value={
                "messages": [
                    HumanMessage(content="prompt"),
                    AIMessage(content="論文調査の結果: Multi-Agent Coordination (2025) を確認しました。"),
                ]
            }
        )
        mock_create_react_agent.return_value = mock_react_graph

        # 実行
        research_agent = ResearchAgent(llm=mock_llm, mcp_url="http://mcp:9000/mcp")
        result = await research_agent.run(base_state)

        # 検証: 戻り値のState更新内容
        assert result["agent_type"] == "research"
        assert result["current_node"] == "research_agent"
        assert result["error"] is None
        assert len(result["events"]) == 2
        assert result["events"][0] == {"agent": "web", "summary": "事前のWeb調査結果"}
        assert result["events"][1] == {
            "agent": "research",
            "summary": "論文調査の結果: Multi-Agent Coordination (2025) を確認しました。",
        }

        # 検証: create_react_agent に渡されたツールが4つに絞られていること
        passed_tools = mock_create_react_agent.call_args.kwargs["tools"]
        assert {t.name for t in passed_tools} == ALLOWED_RESEARCH_TOOLS

        # 検証: プロンプトにSupervisorの指示が含まれ、recursion_limitが設定されていること
        invoke_args, invoke_kwargs = mock_react_graph.ainvoke.call_args
        sent_prompt = invoke_args[0]["messages"][0].content
        assert "openalex_hybrid_searchで論文を検索し" in sent_prompt
        assert invoke_kwargs["config"]["recursion_limit"] == 12

    @pytest.mark.asyncio
    @patch("research_agent.agents.research_agent.MultiServerMCPClient")
    async def test_run_returns_error_when_no_allowed_tools_found(
        self,
        mock_mcp_client_cls: MagicMock,
        mock_llm: MagicMock,
        base_state: ResearchGraphState,
    ) -> None:
        """異常系: MCPサーバーから有効なツールが1つも取得できなかった場合にエラー状態を返すこと。"""
        mock_client_instance = MagicMock()
        # 許可されていないツールのみ返却されたケース
        mock_client_instance.get_tools = AsyncMock(
            return_value=[_create_dummy_tool("health"), _create_dummy_tool("websearch")]
        )
        mock_mcp_client_cls.return_value.__aenter__ = AsyncMock(
            return_value=mock_client_instance
        )
        mock_mcp_client_cls.return_value.__aexit__ = AsyncMock(return_value=None)

        research_agent = ResearchAgent(llm=mock_llm, mcp_url="http://mcp:9000/mcp")
        result = await research_agent.run(base_state)

        assert result["agent_type"] == "research"
        assert result["current_node"] == "research_agent"
        assert result["error"] is not None
        assert result["error"]["code"] == "research_agent_failed"
        assert "有効な調査ツールがMCPサーバーから取得できませんでした" in result["error"]["message"]

    @pytest.mark.asyncio
    @patch("research_agent.agents.research_agent.MultiServerMCPClient")
    async def test_run_handles_mcp_connection_error(
        self,
        mock_mcp_client_cls: MagicMock,
        mock_llm: MagicMock,
        base_state: ResearchGraphState,
    ) -> None:
        """異常系: MCPサーバーへの接続自体が失敗した場合、クラッシュせずGraphError形式を返すこと。"""
        mock_mcp_client_cls.return_value.__aenter__ = AsyncMock(
            side_effect=ConnectionError("Failed to connect to http://mcp:9000/mcp")
        )
        mock_mcp_client_cls.return_value.__aexit__ = AsyncMock(return_value=None)

        research_agent = ResearchAgent(llm=mock_llm, mcp_url="http://mcp:9000/mcp")
        result = await research_agent.run(base_state)

        assert result["error"] is not None
        assert result["error"]["code"] == "research_agent_failed"
        assert "Failed to connect" in result["error"]["message"]
        assert result["error"]["retryable"] is True
