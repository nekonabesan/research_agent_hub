import logging
import os
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langchain_core.tools.structured import StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent

from research_agent.models.agents.state import AgentOutput, ResearchGraphState
from research_agent.agents.output_parser import parse_agent_response

logger = logging.getLogger(__name__)

ALLOWED_RESEARCH_TOOLS = {
    "search_papers",
    "get_pdf",
    "list_container_files",
    "read_container_file",
}
MAX_FILE_READ_CHARS = 14000
MAX_SEARCH_PAPERS_CHARS = 6000


class ResearchAgent:
    """ローカルMCPサーバーを用いて学術論文の検索・PDF取得・読解を行うエージェント。"""

    SYSTEM_PROMPT = """あなたは学術論文調査の専門エージェントです。
Supervisorから割り当てられた「単一の調査タスク（instruction）」を完遂し、正確な学術情報を報告してください。

## 検索クエリのルール（厳守）
- **`search_papers` に渡す `query` は、必ず英語の学術キーワード・論文タイトル・著者名のみを使用してください**（日本語クエリは一切使用禁止です。指示に日本語が含まれる場合も必ず英語へ変換して検索してください）。
- 1回目の検索で目的の論文が見つからない場合は、著者名・略称・主要技術用語（例: `"whole-body NMPC ADMM legged robots Khazoom"`）にキーワードを絞って再検索してください。

## 調査の基本ワークフロー
1. **検索タスクの場合**: `search_papers`（英語クエリ）を使って関連論文を検索し、タイトル・著者・発行年・要旨・PDF URL を整理して報告します。
2. **特定論文の読解タスクの場合**:
   - PDF URL が指示に含まれていれば直接 `get_pdf` でダウンロード・Markdown変換し、`document_id` を取得します（URLが不明な場合のみ `search_papers` で特定してください）。
   - `read_container_file` に `document_id` を渡して本文を読み込み、本文中に記載された数式・手法・実験結果などを詳細に抽出して報告します。

## ハルシネーション防止・報告の厳格ルール
- **取得した論文本文（`read_container_file` の出力）に実際に書かれている数式・数値・手法のみを報告してください。**
- 検索結果に対象論文が見つからない場合や、PDFが取得・読解できなかった場合は、**自身の事前知識で数式や実験結果を推測・捏造することは厳禁**です。「該当論文がOpenAlex検索で見つからなかった（またはPDFを取得できなかった）」と事実のみを報告してください。
- 未取得・未参照の検索候補を「取得失敗」と列挙する必要はありません。あなたが実際に調査・読解した対象の結果のみを明確に報告してください。

## 出力フォーマット（厳守）
最終回答は必ず以下の2つのXMLタグに分けて出力してください。
<summary>
他の調査エージェントやSupervisorが調査状況を把握するための200〜300文字の簡潔な要約（調査した論文タイトル・著者・年、および判明した結論の要点のみ）
</summary>
<content>
最終レポート作成用の詳細な調査結果（論文タイトル、著者・年、数式、手法、実験結果、PDF URLなどの完全版）
</content>
"""

    def __init__(
        self,
        llm: BaseChatModel,
        mcp_url: str | None = None,
    ) -> None:
        self.llm = llm
        self.mcp_url = mcp_url or os.getenv("MCP_URL", "http://mcp:9000/mcp")

    def _trim_paper_content(self, text: str, max_chars: int = MAX_FILE_READ_CHARS) -> str:
        """論文Markdownから参考文献等の肥大化部分を抑えつつ、核心部分を残して切り詰める。"""
        # Referencesセクション以降をカット（大量の引用文献リストによるトークン浪費を防止）
        for marker in ("\n# References", "\n## References", "\nReferences\n"):
            idx = text.find(marker)
            if idx != -1 and idx > 3000:
                text = text[:idx] + "\n\n...(References以降はトークン節約のため省略)..."
                break

        if len(text) <= max_chars:
            return text

        head_len = int(max_chars * 0.8)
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
            return text[:MAX_SEARCH_PAPERS_CHARS]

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

    def _build_prompt(self, state: ResearchGraphState) -> str:
        """割り当てられた個別タスク（instruction）を中心にプロンプトを構築する。"""
        request = state.get("request", {})
        instruction = state.get("instruction", "")
        agent_outputs = state.get("agent_outputs", [])

        parts = [f"### 全体のユーザーリクエスト\n{request}"]

        if instruction:
            parts.append(f"### あなたに割り当てられた担当タスク（最優先）\n{instruction}")

        if agent_outputs:
            history_text = "\n".join(
                f"- [{out.agent_type}] {out.get_summary()}" for out in agent_outputs
            )
            parts.append(f"### 既知の調査コンテキスト（参考）\n{history_text}")

        return "\n\n".join(parts)

    async def run(self, state: ResearchGraphState) -> dict[str, Any]:
        """MCPサーバーに接続して担当の論文調査を実行し、差分Stateを返す。"""
        prompt = self._build_prompt(state)

        try:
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

            agent = create_react_agent(
                model=self.llm,
                tools=research_tools,
                prompt=self.SYSTEM_PROMPT,
            )

            result = await agent.ainvoke(
                {"messages": [HumanMessage(content=prompt)]},
                config={"recursion_limit": 12},
            )

            raw_output = str(result["messages"][-1].content)
            summary, content = parse_agent_response(raw_output)

            # Reducer (operator.add) が有効なため、自身の結果1件のみをリストで返す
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
