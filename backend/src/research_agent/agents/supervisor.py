import json
import logging
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel, Field

from research_agent.models.agents.state import ResearchGraphState, RouteType

logger = logging.getLogger(__name__)


class SupervisorDecision(BaseModel):
    """Supervisorによる次のアクションの判断結果。"""

    reasoning: str = Field(
        description="このルートを選択した簡潔な思考プロセス。"
    )
    next_route: RouteType = Field(
        description="次に実行すべきルート。'research', 'web', 'direct' のいずれか。"
    )
    instruction: str = Field(
        description="次のエージェントへの具体的な調査指示。'direct' の場合は完了理由。"
    )


class Supervisor:
    """ローカルLLM（Ollama / Strata）対応の動的ルーティングSupervisor。"""

    SYSTEM_PROMPT = """あなたはリサーチチームのSupervisorです。
ユーザーのリクエストとこれまでの調査結果を分析し、次に取るべき最適なアクションを決定してください。

## 選択可能なルート
- "research": 学術論文、技術仕様、専門知識の調査が必要な場合
- "web": 最新ニュース、トレンド、一般的なWeb情報が必要な場合
- "direct": すでに回答に十分な情報が集まっている場合、または検索不要な質問の場合

## 判断ルール
1. 同じ調査を何度も繰り返さないでください。
2. 1回の調査で情報が不足している場合は、別のルートや別の観点で補完してください。
3. 必ず以下のJSONフォーマットのみを出力してください。余計な解説は不要です。

{format_instructions}
"""

    def __init__(self, llm: BaseChatModel) -> None:
        self.llm = llm
        # ローカルLLMでのパース成功率を高めるため PydanticOutputParser を併用
        self.parser = PydanticOutputParser(pydantic_object=SupervisorDecision)
        # JSONモードが使える場合は有効化（使えないサーバーでも動作するようフォールバック可能）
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
        request = state.get("request", {})
        agent_outputs = state.get("agent_outputs", [])
        error = state.get("error")

        parts = [f"### ユーザーリクエスト\n{json.dumps(request, ensure_ascii=False)}"]

        if agent_outputs:
            summaries = "\n\n".join(
                f"[{idx}] ({out.agent_type}): {out.content}"
                for idx, out in enumerate(agent_outputs, start=1)
            )
            parts.append(f"### これまでの調査結果（{len(agent_outputs)}件）\n{summaries}")
        else:
            parts.append("### これまでの調査結果\nまだ調査は実行されていません。")

        if error:
            parts.append(
                f"### 直前のエラー\n{json.dumps(error, ensure_ascii=False)}\n"
                "※エラーを考慮し、別ルートで再試行するか 'direct' で終了するか判断してください。"
            )

        return "\n\n".join(parts)


    async def decide(self, state: ResearchGraphState) -> SupervisorDecision:
        """現在のStateをもとに次のルートと指示を決定する。"""
        system_prompt = self.SYSTEM_PROMPT.format(
            format_instructions=self.parser.get_format_instructions()
        )
        context = self._build_context(state)
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=context),
        ]

        try:
            if self._use_native_structured:
                decision: SupervisorDecision = await self.structured_llm.ainvoke(messages)
            else:
                raw_response = await self.llm.ainvoke(messages)
                decision = self.parser.parse(str(raw_response.content))

            logger.info(
                "Supervisor decision: route=%s, reasoning=%s",
                decision.next_route,
                decision.reasoning,
            )
            return decision

        except Exception:
            logger.exception("Supervisorの判断またはJSONパースに失敗しました。'direct'へフォールバックします。")
            return SupervisorDecision(
                reasoning="ローカルLLMの出力パースまたは推論に失敗したため安全側へ倒します。",
                next_route="direct",
                instruction="ルーティング判断エラーのため直接応答へ移行します。",
            )
