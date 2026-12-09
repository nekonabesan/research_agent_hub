import logging
import os
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent

from research_agent.agents.output_parser import parse_agent_response
from research_agent.models.agents.state import AgentOutput, ResearchGraphState

logger = logging.getLogger(__name__)

ALLOWED_WEB_TOOLS = {
    "websearch",
}


class WebAgent:
    """ローカルMCPサーバー（SearXNG連携）を用いてWeb上の最新情報を調査するエージェント。"""

    SYSTEM_PROMPT = """あなたはWeb情報調査の専門エージェントです。
Supervisorからの調査指示に基づき、`websearch` ツールを使って最新ニュース、技術トレンド、実装事例、公式ドキュメントなどのWeb情報を収集・要約してください。

## 調査の基本ワークフロー
1. **検索クエリの実行**: `websearch` を使って適切なキーワードで検索します（日本語・英語のどちらが適しているか判断し、必要に応じてクエリを調整してください）。
2. **結果の精査**: 検索結果のタイトル・スニペット・URLを確認し、信頼性の高い情報源を優先して情報を整理します。
3. **報告**: 収集した情報の要点と、参照元のタイトル・URLを明確に整理して回答してください。

## URL引用の厳格ルール（重要）
- 報告に含めるURLは、検索結果に含まれる **`https://` で始まる正規の一次ソースURL（GitHub、arXiv、公式ドキュメント等）のみ** にしてください。
- `http://go/` で始まるリダイレクト用URLや、長いランダムトークン文字列を含むプロキシURLは**絶対に出力に含めないでください**（正規の `https://` URLが不明な場合は、サイト名やプロジェクト名のみを記載しリンクは貼らないでください）。

## 注意事項
- 学術論文の詳細な数式やPDF本文の取得は専門外（ResearchAgentの担当）です。Web上で得られる情報に集中してください。
- 検索は最大2〜3回程度に留め、十分な情報が得られたら速やかに調査結果のサマリーを出力してください。

## 出力フォーマット（厳守）
最終回答は必ず以下の2つのXMLタグに分けて出力してください。
<summary>
他の調査エージェントやSupervisorが調査状況を把握するための200〜300文字の簡潔な要約（検索した対象、判明した結論、主要なURLのみ）
</summary>
<content>
最終レポート作成用の詳細な調査結果（収集した情報の要点、根拠、正規URLを含む完全版）
</content>
"""

    def __init__(
        self,
        llm: BaseChatModel,
        mcp_url: str | None = None,
    ) -> None:
        self.llm = llm
        self.mcp_url = mcp_url or os.getenv("MCP_URL", "http://mcp:9000/mcp")

    def _filter_tools(self, tools: list[BaseTool]) -> list[BaseTool]:
        """MCPサーバーの全ツールからWeb調査に必要なツールのみを抽出する。"""
        filtered = [tool for tool in tools if tool.name in ALLOWED_WEB_TOOLS]
        logger.debug("Filtered web tools: %s", [t.name for t in filtered])
        return filtered

    def _build_prompt(self, state: ResearchGraphState) -> str:
        """Supervisorからの指示やユーザーリクエストをもとにWeb調査プロンプトを構築する。"""
        request = state.get("request", {})
        instruction = state.get("instruction", "")
        events = state.get("events", [])
        agent_outputs = state.get("agent_outputs", [])

        parts = [f"### 元のユーザーリクエスト\n{request}"]

        if instruction:
            parts.append(f"### Supervisorからの具体的な調査指示\n{instruction}")

        if agent_outputs:
            history_text = "\n".join(
                f"- [{out.agent_type}] {out.get_summary()}" for out in agent_outputs
            )
            parts.append(f"### これまでの調査履歴（重複調査を避けるための参考）\n{history_text}")
        elif events:
            parts.append(
                f"### これまでの調査履歴（重複調査を避けるための参考）\n{str(events)[:1000]}"
            )

        return "\n\n".join(parts)

    async def run(self, state: ResearchGraphState) -> dict[str, Any]:
        """MCPサーバーに接続して自律的なWeb検索を実行し、State更新用の辞書を返す。"""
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
            web_tools = self._filter_tools(all_tools)

            if not web_tools:
                raise RuntimeError(
                    f"有効なWeb検索ツールがMCPサーバーから取得できませんでした: {self.mcp_url}"
                )

            agent = create_react_agent(
                model=self.llm,
                tools=web_tools,
                prompt=self.SYSTEM_PROMPT,
            )

            result = await agent.ainvoke(
                {"messages": [HumanMessage(content=prompt)]},
                config={"recursion_limit": 8},
            )

            raw_output = str(result["messages"][-1].content)
            summary, content = parse_agent_response(raw_output)

            return {
                "events": [{
                    "agent": "web", 
                    "summary": summary
                }],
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
