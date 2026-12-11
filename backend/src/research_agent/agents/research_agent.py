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

ALLOWED_RESEARCH_TOOLS = {
    "search_papers",
    "get_pdf",
    "list_container_files",
    "read_container_file",
}
# ローカルLLMのコンテキストオーバーフロー防止とPrefill高速化のための安全上限
MAX_FILE_READ_CHARS = 8500
MAX_SEARCH_PAPERS_CHARS = 4000


class ResearchAgent:
    """ローカルMCPサーバーを用いて学術論文の検索・PDF取得・読解を行うエージェント。"""

    SYSTEM_PROMPT = """あなたは学術論文調査の専門エージェントです。
割り当てられた単一の調査タスクを完遂し、事実・数式・数値・URLのみを簡潔に抽出してください。

## 検索クエリのルール（厳守）
- **`search_papers` に渡す `query` は、必ず英語の学術キーワード・論文タイトル・著者名のみを使用してください**（日本語クエリは一切使用禁止です）。

## 調査ワークフロー
1. **検索タスク**: `search_papers`（英語クエリ）で検索し、タイトル・著者・年・要旨・PDF URLを抽出する。
2. **論文読解タスク**: PDF URLがあれば直接 `get_pdf` で変換し、`read_container_file` で本文を読み込み、記載されている数式・手法・実験結果を抽出する。

## ハルシネーション防止ルール
- 取得した論文本文に実際に書かれている数式・数値・手法のみを報告し、事前知識での推測・捏造は厳禁です。見つからない場合は事実のみを報告してください。
- 最終回答の文章整形は後続エージェントが行うため、**冗長な解説は不要**です。高密度な箇条書きメモとして出力してください。

## 出力フォーマット（厳守・合計1000文字以内）
<summary>
150文字以内の要約（論文タイトル・著者・年・結論の要点）
</summary>
<content>
- 論文タイトル・著者・発行年・PDF URL
- 本文から抽出した数式・手法・実験数値の箇条書き（冗長な文章は書かない）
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

    def _trim_paper_content(self, text: str, max_chars: int = MAX_FILE_READ_CHARS) -> str:
        """論文Markdownから参考文献等の肥大化部分を抑えつつ、核心部分を残して切り詰める。"""
        for marker in ("\n# References", "\n## References", "\nReferences\n"):
            idx = text.find(marker)
            if idx != -1 and idx > 2500:
                text = text[:idx] + "\n\n...(References以降はトークン節約のため省略)..."
                break

        if len(text) <= max_chars:
            return text

        head_len = int(max_chars * 0.75)
        tail_len = max_chars - head_len - 50
        return (
            f"{text[:head_len]}"
            f"\n\n...(中略: 全文 {len(text)} 文字中 {max_chars} 文字を抽出)...\n\n"
            f"{text[-tail_len:]}"
        )

    def _wrap_research_tool(self, tool: BaseTool) -> BaseTool:
        """MCPツールの返却テキストがコンテキスト上限を超えないよう保護するラッパー。"""
        if tool.name not in {"read_container_file", "search_papers"}:
            return tool

        async def _bounded_tool(**kwargs: Any) -> str:
            raw_result = await tool.ainvoke(kwargs)
            text = str(raw_result)
            if tool.name == "read_container_file":
                return self._trim_paper_content(text, MAX_FILE_READ_CHARS)
            if len(text) <= MAX_SEARCH_PAPERS_CHARS:
                return text
            return text[:MAX_SEARCH_PAPERS_CHARS] + "\n...(以降の検索結果は省略)"

        return StructuredTool.from_function(
            coroutine=_bounded_tool,
            name=tool.name,
            description=tool.description,
            args_schema=tool.args_schema,
        )

    def _filter_tools(self, tools: list[BaseTool]) -> list[BaseTool]:
        """MCPサーバーの全ツールから学術調査に必要なツールのみを抽出する。"""
        return [
            self._wrap_research_tool(tool)
            for tool in tools
            if tool.name in ALLOWED_RESEARCH_TOOLS
        ]

    async def _get_research_tools(self) -> list[BaseTool]:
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
        research_tools = self._filter_tools(all_tools)
        if not research_tools:
            raise RuntimeError(
                f"有効な調査ツールがMCPサーバーから取得できませんでした: {self.mcp_url}"
            )
        self._cached_tools = research_tools
        return research_tools

    def _build_prompt(self, state: ResearchGraphState) -> str:
        """割り当てられた個別タスク（instruction）を中心に最小限のコンテキストでプロンプトを構築する。"""
        request = state.get("request", {})
        instruction = state.get("instruction", "")
        agent_outputs = state.get("agent_outputs", [])

        parts: list[str] = []
        if instruction:
            parts.append(f"### 担当タスク（最優先）\n{instruction}")

        conversation_text = extract_clean_conversation(request)
        parts.append(f"### 背景（直近のユーザー質問）\n{conversation_text}")

        if agent_outputs:
            history_text = "\n".join(
                f"- [{out.agent_type}] {out.get_summary(max_chars=250)}"
                for out in agent_outputs
            )
            parts.append(f"### 既知の調査コンテキスト\n{history_text}")

        return "\n\n".join(parts)

    async def run(self, state: ResearchGraphState) -> dict[str, Any]:
        """MCPサーバーに接続して担当の論文調査を実行し、差分Stateを返す。"""
        prompt = self._build_prompt(state)

        try:
            research_tools = await self._get_research_tools()

            agent = create_react_agent(
                model=self.llm,
                tools=research_tools,
                prompt=self.SYSTEM_PROMPT,
            )

            result = await agent.ainvoke(
                {"messages": [HumanMessage(content=prompt)]},
                config={"recursion_limit": 10},
            )

            raw_output = str(result["messages"][-1].content)
            summary, content = parse_agent_response(raw_output)

            return {
                "events": [{"agent": "research", "summary": summary}],
                "agent_outputs": [
                    AgentOutput(
                        agent_type="research",
                        content=content,
                        summary=summary,
                    )
                ],
                "agent_type": "research",
                "current_node": "research_agent",
                "error": None,
            }

        except Exception as error:
            logger.exception("ResearchAgentの実行中にエラーが発生しました")
            return {
                "agent_type": "research",
                "current_node": "research_agent",
                "error": {
                    "code": "research_agent_failed",
                    "message": str(error),
                    "status": 500,
                    "retryable": True,
                },
            }
