import logging
import os
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langchain_core.tools.structured import StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent

from research_agent.agents.output_parser import parse_agent_response
from research_agent.agents.supervisor import extract_clean_conversation
from research_agent.models.agents.state import AgentOutput, ResearchGraphState

logger = logging.getLogger(__name__)

ALLOWED_WEB_TOOLS = {
    "websearch",
}
MAX_WEB_SEARCH_CHARS = 3500


class WebAgent:
    """ローカルMCPサーバー（SearXNG連携）を用いてWeb上の最新情報を調査するエージェント。"""

    SYSTEM_PROMPT = """あなたはWeb情報調査の専門エージェントです。
調査指示に基づき `websearch` で情報を収集し、事実と正規URLのみを簡潔に抽出してください。

## ルール
1. `websearch` は最大2回までに留め、十分な情報が得られたら速やかに結果を出力してください。
2. URLは検索結果に含まれる **`https://` で始まる正規の一次ソースURLのみ** を記載し、`http://go/` 等のリダイレクトURLや長いランダム文字列を含むプロキシURLは絶対に含めないでください。
3. 最終回答の文章整形は後続エージェントが行うため、**長文の解説は不要**です。事実・数値・結論の要点のみを箇条書きで高密度に出力してください。

## 出力フォーマット（厳守・合計600文字以内）
<summary>
100文字以内の要約と主要URL
</summary>
<content>
- 事実・数値・仕様の箇条書き（冗長な文章は書かない）
- 参照元タイトル: https://...
</content>
"""

    def __init__(
        self,
        llm: BaseChatModel,
        mcp_url: str | None = None,
    ) -> None:
        self.llm = llm
        self.mcp_url = mcp_url or os.getenv("MCP_URL", "http://mcp:9000/mcp")
        self._cached_tools: list[BaseTool] | None = None

    def _wrap_web_tool(self, tool: BaseTool) -> BaseTool:
        """websearch結果がコンテキストを圧迫しないよう上限でトリミングする。"""

        async def _bounded_web_tool(**kwargs: Any) -> str:
            raw_result = await tool.ainvoke(kwargs)
            text = str(raw_result)
            if len(text) <= MAX_WEB_SEARCH_CHARS:
                return text
            return text[:MAX_WEB_SEARCH_CHARS] + "\n...(以降の検索結果はトークン節約のため省略)"

        return StructuredTool.from_function(
            coroutine=_bounded_web_tool,
            name=tool.name,
            description=tool.description,
            args_schema=tool.args_schema,
        )

    def _filter_tools(self, tools: list[BaseTool]) -> list[BaseTool]:
        """MCPサーバーの全ツールからWeb調査に必要なツールのみを抽出・ラップする。"""
        filtered = [
            self._wrap_web_tool(tool)
            for tool in tools
            if tool.name in ALLOWED_WEB_TOOLS
        ]
        logger.debug("Filtered web tools: %s", [t.name for t in filtered])
        return filtered

    async def _get_web_tools(self) -> list[BaseTool]:
        """MCPツール定義をインスタンス内でキャッシュして接続オーバーヘッドを防ぐ。"""
        if self._cached_tools is not None:
            return self._cached_tools

        mcp_client = MultiServerMCPClient(
            {
                "research_mcp": {
                    "url": self.mcp_url,
                    "transport": "streamable_http",
                }
            }
        )
        all_tools = await mcp_client.get_tools()
        web_tools = self._filter_tools(all_tools)
        if not web_tools:
            raise RuntimeError(
                f"有効なWeb検索ツールがMCPサーバーから取得できませんでした: {self.mcp_url}"
            )
        self._cached_tools = web_tools
        return web_tools

    def _build_prompt(self, state: ResearchGraphState) -> str:
        """Supervisorからの指示を中心に最小限のコンテキストでプロンプトを構築する。"""
        request = state.get("request", {})
        instruction = state.get("instruction", "")
        agent_outputs = state.get("agent_outputs", [])

        parts: list[str] = []
        if instruction:
            parts.append(f"### 調査指示\n{instruction}")

        conversation_text = extract_clean_conversation(request)
        parts.append(f"### 背景（直近のユーザー質問）\n{conversation_text}")

        if agent_outputs:
            history_text = "\n".join(
                f"- [{out.agent_type}] {out.get_summary(max_chars=250)}"
                for out in agent_outputs
            )
            parts.append(f"### 既知の調査結果（重複検索の回避用）\n{history_text}")

        return "\n\n".join(parts)

    async def run(self, state: ResearchGraphState) -> dict[str, Any]:
        """MCPサーバーに接続して自律的なWeb検索を実行し、State更新用の辞書を返す。"""
        prompt = self._build_prompt(state)

        try:
            web_tools = await self._get_web_tools()

            agent = create_react_agent(
                model=self.llm,
                tools=web_tools,
                prompt=self.SYSTEM_PROMPT,
            )

            result = await agent.ainvoke(
                {"messages": [HumanMessage(content=prompt)]},
                config={"recursion_limit": 6},
            )

            raw_output = str(result["messages"][-1].content)
            summary, content = parse_agent_response(raw_output)

            return {
                "events": [{"agent": "web", "summary": summary}],
                "agent_outputs": [
                    AgentOutput(
                        agent_type="web",
                        content=content,
                        summary=summary,
                    )
                ],
                "agent_type": "web",
                "current_node": "web_agent",
                "error": None,
            }

        except Exception as error:
            logger.exception("WebAgentの実行中にエラーが発生しました")
            return {
                "agent_type": "web",
                "current_node": "web_agent",
                "error": {
                    "code": "web_agent_failed",
                    "message": str(error),
                    "status": 500,
                    "retryable": True,
                },
            }
