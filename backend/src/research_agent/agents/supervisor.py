import json
import logging
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel, Field

from research_agent.models.agents.state import ResearchGraphState

logger = logging.getLogger(__name__)

MAX_HISTORY_MESSAGES = 6
MAX_MESSAGE_CHARS = 1200


def extract_clean_conversation(request: dict[str, Any]) -> str:
    """request辞書から不要なtoolsスキーマやメタデータを除外し、直近の会話履歴のみを抽出する。"""
    messages = request.get("messages")
    if not isinstance(messages, list) or not messages:
        # messagesがない場合のみフォールバック（toolsは除外）
        filtered = {k: v for k, v in request.items() if k != "tools"}
        return json.dumps(filtered, ensure_ascii=False)[:3000]

    recent = messages[-MAX_HISTORY_MESSAGES:]
    lines: list[str] = []
    for msg in recent:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role", "user"))
        content = msg.get("content", "")
        if isinstance(content, list):
            text_parts = [
                str(part.get("text", ""))
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            ]
            content_str = "\n".join(text_parts)
        else:
            content_str = str(content or "")

        if not content_str.strip():
            continue
        if len(content_str) > MAX_MESSAGE_CHARS:
            content_str = content_str[:MAX_MESSAGE_CHARS] + "...(省略)"
        lines.append(f"[{role}]: {content_str}")

    return "\n".join(lines) if lines else "(空のメッセージ)"


class SubTask(BaseModel):
    """並列スポーンする個別の調査タスク。"""

    route: Literal["research", "web"] = Field(
        description="'research'（学術論文）または 'web'（一般Web検索）"
    )
    instruction: str = Field(
        description="具体的な調査指示（論文検索・読解は必ず英語キーワードを指定）"
    )


class SupervisorDecision(BaseModel):
    """Supervisorによるタスク分割・スポーン判断の結果。"""

    tasks: list[SubTask] = Field(
        default_factory=list,
        description="並列実行する個別タスクのリスト（最大3件）。調査不要なら空リスト []。",
    )


class Supervisor:
    """ローカルLLM対応の軽量タスク分割・並列スポーン型オーケストレーター。"""

    SYSTEM_PROMPT = """あなたはリサーチチームのSupervisorです。
ユーザーの質問に答えるために外部調査が必要か判断し、必要な場合のみ並列実行するタスク（最大3件）をJSONで出力してください。

## ルール
1. "research": 学術論文の検索・PDF読解。**instruction内の検索キーワード・論文タイトル・著者名は必ず英語表記に翻訳して指定すること**（日本語禁止）。
2. "web": 最新ニュース、トレンド、実装事例、公式ドキュメント等の一般Web検索。
3. すでに論文候補が挙がっており詳細な数式や実験結果が必要な場合は、論文ごとに "research" の読解タスクを割り当てること。
4. 一般知識で直接回答できる場合や、すでに十分な調査結果がある場合は `tasks` を空リスト `[]` にすること。
5. 同じ調査を繰り返さないこと。

## 出力JSON形式（この形式のみ出力・解説不要）
{"tasks": [{"route": "web", "instruction": "具体的な調査指示"}]}
"""

    def __init__(self, llm: BaseChatModel) -> None:
        self.llm = llm
        self.parser = PydanticOutputParser(pydantic_object=SupervisorDecision)
        try:
            self.structured_llm = llm.with_structured_output(
                SupervisorDecision,
                method="json_mode",
            )
            self._use_native_structured = True
        except Exception:
            self.structured_llm = llm
            self._use_native_structured = False

    def _build_context(self, state: ResearchGraphState) -> str:
        """現在のStateからノイズを省いた判断材料を構築する。"""
        request = state.get("request", {})
        agent_outputs = state.get("agent_outputs", [])
        error = state.get("error")

        conversation_text = extract_clean_conversation(request)
        parts = [f"### ユーザーとの会話履歴\n{conversation_text}"]

        if agent_outputs:
            summaries = "\n".join(
                f"[{idx}] ({out.agent_type}): {out.get_summary(max_chars=400)}"
                for idx, out in enumerate(agent_outputs, start=1)
            )
            parts.append(f"### これまでの調査結果サマリー（{len(agent_outputs)}件）\n{summaries}")
        else:
            parts.append("### これまでの調査結果\n未実行")

        if error:
            parts.append(
                f"### 直前のエラー\n{error.get('message', str(error))[:300]}\n"
                "※別ルートで再試行するか tasks=[] で終了するか判断してください。"
            )

        return "\n\n".join(parts)

    async def decide(self, state: ResearchGraphState) -> SupervisorDecision:
        """現在のStateをもとに次にスポーンするタスクリストを決定する。"""
        context = self._build_context(state)
        messages = [
            SystemMessage(content=self.SYSTEM_PROMPT),
            HumanMessage(content=context),
        ]

        try:
            if self._use_native_structured:
                decision: SupervisorDecision = await self.structured_llm.ainvoke(messages)
            else:
                raw_response = await self.llm.ainvoke(messages)
                decision = self.parser.parse(str(raw_response.content))

            logger.info("Supervisor decision: tasks_count=%d", len(decision.tasks))
            return decision

        except Exception:
            logger.exception(
                "Supervisorの判断またはJSONパースに失敗しました。tasks=[] へフォールバックします。"
            )
            return SupervisorDecision(tasks=[])
