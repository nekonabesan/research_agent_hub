import logging
from collections.abc import Callable
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from research_agent.models.agents.state import AgentOutput, ResearchGraphState

logger = logging.getLogger(__name__)


class FinalizeAgent:
    """収集されたすべての AgentOutput を統合し、最終回答をストリーミング生成するエージェント。"""

    SYSTEM_PROMPT = """あなたはリサーチチームの最終回答作成担当です。
ユーザーのリクエストと、専門エージェントたちが収集した調査結果（agent_outputs）をもとに、正確で分かりやすい最終回答を作成してください。

## 回答作成のルール
- 調査結果（論文タイトル、著者・年、数式、URL、主要な知見など）がある場合は根拠として明確に引用してください。
- 複数の調査結果（学術論文とWeb検索など）がある場合は、矛盾や補完関係を整理して統合してください。
- 調査結果が空（直接回答ルート）の場合は、あなたの知識をもとに丁寧かつ簡潔に回答してください。
- 情報が不十分な点や推測が含まれる場合は、その旨を正直に明記してください。
"""

    def __init__(self, llm: BaseChatModel) -> None:
        self.llm = llm

    def _build_prompt(self, state: ResearchGraphState) -> str:
        """ユーザーリクエストと集約された agent_outputs から最終生成用プロンプトを構築する。"""
        request = state.get("request", {})
        agent_outputs = state.get("agent_outputs", [])
        error = state.get("error")

        parts = [f"### ユーザーリクエスト\n{request}"]

        if agent_outputs:
            formatted_outputs = "\n\n".join(
                f"#### [{idx}] 担当エージェント: {out.agent_type}\n{out.content}"
                for idx, out in enumerate(agent_outputs, start=1)
            )
            parts.append(f"### 収集された調査結果一覧\n{formatted_outputs}")
        else:
            parts.append("### 収集された調査結果一覧\n（外部調査なし・直接回答モード）")

        if error:
            parts.append(
                f"### 一部調査で発生したエラー情報\n{error}\n"
                "※利用可能な情報のみで回答を構成し、必要に応じて取得できなかった旨を補足してください。"
            )

        return "\n\n".join(parts)

    async def run(
        self,
        state: ResearchGraphState,
        emit_stream: Callable[[dict[str, object]], None] | None = None,
    ) -> dict[str, Any]:
        """
        最終回答をLLMでストリーミング生成し、State更新用辞書を返す。
        """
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
            existing_events = list(state.get("events") or [])
            existing_outputs = list(state.get("agent_outputs") or [])

            return {
                "events": [*existing_events, {"agent": "finalize", "summary": final_text}],
                "agent_outputs": [
                    *existing_outputs,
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
