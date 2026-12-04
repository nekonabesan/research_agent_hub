import logging
import os
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent

from research_agent.models.agents.state import AgentOutput, ResearchGraphState

logger = logging.getLogger(__name__)

ALLOWED_RESEARCH_TOOLS = {
    "openalex_hybrid_search",
    "get_pdf",
    "list_container_files",
    "read_container_file",
}


class ResearchAgent:
    """ローカルMCPサーバーを用いて学術論文の検索・PDF取得・読解を行うエージェント。"""

    SYSTEM_PROMPT = """あなたは学術論文調査の専門エージェントです。
Supervisorから割り当てられた「単一の調査タスク（instruction）」を完遂し、正確な学術情報を報告してください。

## 検索クエリのルール（厳守）
- **`openalex_hybrid_search` に渡す `query` は、必ず英語の学術キーワード・論文タイトル・著者名のみを使用してください**（日本語クエリは一切使用禁止です。指示に日本語が含まれる場合も必ず英語へ変換して検索してください）。
- 1回目の検索で目的の論文が見つからない場合は、著者名・略称・主要技術用語（例: `"whole-body NMPC ADMM legged robots Khazoom"`）にキーワードを絞って再検索してください。

## 調査の基本ワークフロー
1. **検索タスクの場合**: `openalex_hybrid_search`（英語クエリ）を使って関連論文を検索し、タイトル・著者・発行年・要旨・PDF URL を整理して報告します。
2. **特定論文の読解タスクの場合**:
   - PDF URL が指示に含まれていれば直接 `get_pdf` でダウンロード・Markdown変換し、`document_id` を取得します（URLが不明な場合のみ `openalex_hybrid_search` で特定してください）。
   - `read_container_file` に `document_id` を渡して本文を読み込み、本文中に記載された数式・手法・実験結果などを詳細に抽出して報告します。

## ハルシネーション防止・報告の厳格ルール
- **取得した論文本文（`read_container_file` の出力）に実際に書かれている数式・数値・手法のみを報告してください。**
- 検索結果に対象論文が見つからない場合や、PDFが取得・読解できなかった場合は、**自身の事前知識で数式や実験結果を推測・捏造することは厳禁**です。「該当論文がOpenAlex検索で見つからなかった（またはPDFを取得できなかった）」と事実のみを報告してください。
- 未取得・未参照の検索候補を「取得失敗」と列挙する必要はありません。あなたが実際に調査・読解した対象の結果のみを明確に報告してください。
"""

    def __init__(
        self,
        llm: BaseChatModel,
        mcp_url: str | None = None,
    ) -> None:
        self.llm = llm
        self.mcp_url = mcp_url or os.getenv("MCP_URL", "http://mcp:9000/mcp")

    def _filter_tools(self, tools: list[BaseTool]) -> list[BaseTool]:
        """MCPサーバーの全ツールから学術調査に必要なツールのみを抽出する。"""
        return [tool for tool in tools if tool.name in ALLOWED_RESEARCH_TOOLS]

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
                f"- [{out.agent_type}] {out.content[:500]}..."
                if len(out.content) > 500
                else f"- [{out.agent_type}] {out.content}"
                for out in agent_outputs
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

            final_message = str(result["messages"][-1].content)

            # Reducer (operator.add) が有効なため、自身の結果1件のみをリストで返す
            return {
                "events": [{"agent": "research", "summary": final_message}],
                "agent_outputs": [
                    AgentOutput(agent_type="research", content=final_message)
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
