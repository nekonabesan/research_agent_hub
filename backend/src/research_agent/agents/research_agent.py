import logging
import os
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent

from research_agent.models.agents.state import (
    ResearchGraphState,
    AgentOutput,
)

logger = logging.getLogger(__name__)

# ResearchAgentに許可するMCPツールのみをホワイトリスト定義
ALLOWED_RESEARCH_TOOLS = {
    "openalex_hybrid_search",
    "get_pdf",
    "list_container_files",
    "read_container_file",
}


class ResearchAgent:
    """ローカルMCPサーバーを用いて学術論文の検索・PDF取得・読解を行うエージェント。"""

    SYSTEM_PROMPT = """あなたは学術論文調査の専門エージェントです。
Supervisorからの調査指示に基づき、提供されたツールを使って正確な学術情報を収集・要約してください。

## 調査の基本ワークフロー
1. **論文検索**: まず `openalex_hybrid_search` を使って関連性の高い論文を検索します（`openalex_search` ではなくこちらを優先使用してください）。
2. **本文の取得（必要な場合）**: 要旨（Abstract）だけでは詳細が不足しており、PDFのURLが取得できる場合は `get_pdf` でダウンロード・Markdown変換を実行し、`document_id` を取得します。
3. **本文の読解**: `read_container_file` に `document_id` を渡して本文を読み込みます（保存済みファイル一覧が必要な場合は `list_container_files` を使用）。
4. **報告**: 収集した論文のタイトル、著者・発行年、重要な知見、および参照元URL/IDを整理して回答してください。

## 注意事項
- 一度に大量のPDFを読み込みすぎず、最も関連性の高い論文（1〜2本程度）に絞って深掘りしてください。
- 調査結果が十分に得られたら、ツール呼び出しを終了して調査結果のサマリーを出力してください。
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
        filtered = [tool for tool in tools if tool.name in ALLOWED_RESEARCH_TOOLS]
        logger.debug("Filtered research tools: %s", [t.name for t in filtered])
        return filtered

    def _build_prompt(self, state: ResearchGraphState) -> str:
        """Supervisorからの指示やユーザーリクエストをもとに調査プロンプトを構築する。"""
        request = state.get("request", {})
        instruction = state.get("instruction", "")
        events = state.get("events", [])

        parts = [f"### 元のユーザーリクエスト\n{request}"]

        if instruction:
            parts.append(f"### Supervisorからの具体的な調査指示\n{instruction}")

        if events:
            parts.append(
                f"### これまでの調査履歴（重複調査を避けるための参考）\n{events}"
            )

        return "\n\n".join(parts)

    async def run(self, state: ResearchGraphState) -> dict[str, Any]:
        """
        MCPサーバーに接続して自律的な論文調査を実行し、State更新用の辞書を返す。
        """
        prompt = self._build_prompt(state)

        try:
            # langchain-mcp-adapters 0.1.0以降はコンテキストマネージャを使わず直接インスタンス化する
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

            # サブエージェント（ReActグラフ）を構築して実行
            agent = create_react_agent(
                model=self.llm,
                tools=research_tools,
                prompt=self.SYSTEM_PROMPT,
            )

            # 無限ツールループを防ぐため recursion_limit を設定
            result = await agent.ainvoke(
                {"messages": [HumanMessage(content=prompt)]},
                config={"recursion_limit": 12},
            )

            # run() の正常終了時の戻り値
            final_message = str(result["messages"][-1].content)
            existing_events = list(state.get("events") or [])
            existing_outputs = list(state.get("agent_outputs") or [])

            return {
                "events": [*existing_events, {"agent": "research", "summary": final_message}],
                "agent_outputs": [
                    *existing_outputs,
                    AgentOutput(agent_type="research", content=final_message),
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
