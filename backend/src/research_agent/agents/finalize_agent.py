import logging
from collections.abc import Callable
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from research_agent.agents.supervisor import extract_clean_conversation
from research_agent.models.agents.state import AgentOutput, ResearchGraphState

logger = logging.getLogger(__name__)

# ローカルLLM（8k〜16kコンテキスト前提）でのトークンオーバーフローを防ぐ安全予算
MAX_AGENT_OUTPUT_CHARS = 3500
TOTAL_OUTPUT_BUDGET_CHARS = 9000


class FinalizeAgent:
    """収集されたすべての AgentOutput を統合し、最終回答をストリーミング生成するエージェント。"""

    SYSTEM_PROMPT = """あなたはリサーチチームの最終回答作成担当です。
ユーザーの質問と、専門エージェントたちが収集した調査メモ（agent_outputs）をもとに、正確で分かりやすい最終回答を作成してください。

## 回答作成・統合のルール
1. **根拠の明記**: 論文タイトル、著者・年、数式、数値、主要な知見は根拠として明確に引用してください。
2. **並列調査結果の統合・矛盾解消**:
   - 複数の調査結果を重複なく整理・統合してください。
   - **重要**: あるエージェントが「該当論文が見つからなかった」と報告していても、**別のエージェントが該当論文を発見・取得できている場合は、発見できた側の正確な情報のみを採用し、「見つからなかった」という注意書きは最終回答に含めないでください。**
3. **URL引用の厳格ルール**:
   - リンクには **`https://` で始まる正規の一次ソースURL（GitHub、arXiv、公式ドキュメント等）のみ** を使用し、`http://go/` 等のリダイレクトURLや不自然なトークン文字列を含むプロキシURLは完全に除外してください。
4. **直接回答モード**: 調査結果が空（直接回答ルート）の場合は、あなたの知識をもとに丁寧かつ簡潔に回答してください。
5. **誠実性**: すべてのエージェントを通じても情報が不十分な点がある場合は、その旨を正直に明記してください。
"""

    def __init__(self, llm: BaseChatModel) -> None:
        self.llm = llm

    def _build_prompt(self, state: ResearchGraphState) -> str:
        """ノイズを省いたユーザー会話と集約された agent_outputs から最終生成用プロンプトを構築する。"""
        request = state.get("request", {})
        agent_outputs = state.get("agent_outputs", [])
        error = state.get("error")

        conversation_text = extract_clean_conversation(request)
        parts = [f"### ユーザーとの会話履歴\n{conversation_text}"]

        if agent_outputs:
            per_item_limit = min(
                MAX_AGENT_OUTPUT_CHARS,
                max(1500, TOTAL_OUTPUT_BUDGET_CHARS // len(agent_outputs)),
            )
            formatted_outputs = "\n\n".join(
                (
                    f"#### [{idx}] 担当エージェント: {out.agent_type}"
                    f"\n{out.content[:per_item_limit]}"
                )
                for idx, out in enumerate(agent_outputs, start=1)
            )
            parts.append(f"### 収集された調査メモ一覧\n{formatted_outputs}")
        else:
            parts.append("### 収集された調査メモ一覧\n（外部調査なし・直接回答モード）")

        if error:
            parts.append(
                f"### 一部調査で発生したエラー情報\n{error.get('message', str(error))[:300]}\n"
                "※利用可能な情報のみで回答を構成し、必要に応じて取得できなかった旨を補足してください。"
            )

        return "\n\n".join(parts)

    async def run(
        self,
        state: ResearchGraphState,
        emit_stream: Callable[[dict[str, object]], None] | None = None,
    ) -> dict[str, Any]:
        """最終回答をLLMでストリーミング生成し、State更新用辞書を返す。"""
        prompt = self._build_prompt(state)
        messages = [
            SystemMessage(content=self.SYSTEM_PROMPT),
            HumanMessage(content=prompt),
        ]

        full_response: list[str] = []
        try:
            async for chunk in self.llm.astream(messages):
                text = str(chunk.content or "")
                if text:
                    full_response.append(text)
                    if emit_stream:
                        emit_stream({"kind": "content", "content": text})

            if emit_stream:
                emit_stream({"kind": "finish", "content": "stop"})

            final_text = "".join(full_response)
            return {
                "events": [{"agent": "finalize", "summary": final_text}],
                "agent_outputs": [
                    AgentOutput(agent_type="finalize", content=final_text),
                ],
                "agent_type": "finalize",
                "current_node": "finalize",
                "error": None,
            }

        except Exception as exc:
            logger.exception("FinalizeAgentで回答生成中にエラーが発生しました")
            return {
                "agent_type": "finalize",
                "current_node": "finalize",
                "error": {
                    "code": "finalize_failed",
                    "message": str(exc),
                    "status": 500,
                    "retryable": True,
                },
            }
