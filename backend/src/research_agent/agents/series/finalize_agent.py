import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from research_agent.agents.utility.prompt import (
    extract_clean_conversation,
    load_system_prompt,
)
from research_agent.models.agents.state import AgentOutput, ResearchGraphState

logger = logging.getLogger(__name__)

MAX_AGENT_OUTPUT_CHARS = 8000
TOTAL_OUTPUT_BUDGET_CHARS = 20000


class FinalizeAgent:
    """直列収集されたすべての AgentOutput を統合し、最終回答をストリーミング生成するエージェント。"""

    def __init__(self, llm: BaseChatModel) -> None:
        self.llm = llm
        prompt_dir = Path(__file__).resolve().parent.parent / "system_prompt"
        self.system_prompt = load_system_prompt("finalize_agent.md", prompt_dir)

    def _build_prompt(self, state: ResearchGraphState) -> str:
        """ユーザー会話と集約された agent_outputs から最終生成用プロンプトを構築する。"""
        conversation_text = extract_clean_conversation(state.get("request", {}))
        agent_outputs = state.get("agent_outputs", [])
        error = state.get("error")

        parts = [f"### ユーザーとの会話履歴\n{conversation_text}"]

        if agent_outputs:
            per_item_limit = min(
                MAX_AGENT_OUTPUT_CHARS,
                max(2000, TOTAL_OUTPUT_BUDGET_CHARS // len(agent_outputs)),
            )
            categories = (
                ("paper_search", "論文検索の候補一覧"),
                ("paper_reader", "論文精読レポート"),
                ("web", "Web検索結果"),
                ("direct", "その他の調査"),
            )
            for agent_type, label in categories:
                entries = [out for out in agent_outputs if out.agent_type == agent_type]
                if not entries:
                    continue
                formatted_entries = []
                for idx, out in enumerate(entries, start=1):
                    incomplete = bool(out.metadata and out.metadata.get("status") == "incomplete")
                    suffix = "（途中中断）" if incomplete else ""
                    body = out.content[:per_item_limit]
                    if len(out.content) > per_item_limit:
                        body += "\n...(省略)"
                    formatted_entries.append(f"#### [{idx}] {label}{suffix}\n{body}")
                parts.append(f"### {label}\n" + "\n\n".join(formatted_entries))
        else:
            parts.append("### 収集された調査メモ一覧\n（外部調査なし・直接回答モード）")

        if error:
            err_msg = error.get("message", str(error)) if isinstance(error, dict) else str(error)
            parts.append(
                f"### 一部調査で発生したエラー情報\n{err_msg[:300]}\n"
                "※生のシステムエラーやJSONはそのまま出力せず、取得できた範囲の情報と代替案を自然な日本語で案内してください。"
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
            SystemMessage(content=self.system_prompt),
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
            logger.exception("Series FinalizeAgentで回答生成中にエラーが発生しました")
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
