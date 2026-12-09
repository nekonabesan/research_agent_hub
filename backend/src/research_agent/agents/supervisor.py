import json
import logging
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel, Field

from research_agent.models.agents.state import ResearchGraphState

logger = logging.getLogger(__name__)


class SubTask(BaseModel):
    """並列スポーンする個別の調査タスク。"""

    route: Literal["research", "web"] = Field(
        description="タスクを実行するエージェント種別。学術論文なら 'research'、Web検索なら 'web'。"
    )
    instruction: str = Field(
        description="このエージェントが単独で完結して実行できる具体的な調査指示（論文タイトル/IDや検索クエリを明記）。"
    )


class SupervisorDecision(BaseModel):
    """Supervisorによるタスク分割・スポーン判断の結果。"""

    reasoning: str = Field(
        description="なぜこのタスク分割（または完了判断）を行ったかの簡潔な思考プロセス。"
    )
    tasks: list[SubTask] = Field(
        default_factory=list,
        description=(
            "並列実行する個別タスクのリスト（最大3件まで）。"
            "すでに十分な情報が揃っている場合や、検索不要で直接回答できる場合は空リスト [] を返す。"
        ),
    )


class Supervisor:
    """ローカルLLM対応のタスク分割・並列スポーン型オーケストレーター。"""

    SYSTEM_PROMPT = """あなたはリサーチチームのSupervisorです。
ユーザーのリクエストとこれまでの調査結果を分析し、次に並列実行すべき調査タスクリスト（tasks）を決定してください。

## エージェントの役割
- "research": 学術論文の検索（search_papers）、PDFダウンロード（get_pdf）、本文読解
- "web": 最新ニュース、トレンド、実装事例、一般Web情報の検索（websearch）

## タスク分割のルール（重要）
1. 複数の論文を深掘りする場合や複数の検索観点がある場合は、**論文1本ごと・検索テーマごとに個別の SubTask に分割**して `tasks` に列挙してください（各エージェントが並列起動します）。
2. 1回のスポーンで生成するタスクは**最大3件まで**に絞ってください。
3. **【検索クエリ英語化ルール】** `"research"` タスクの `instruction` を作成する際は、ユーザーからの質問が日本語であっても、**OpenAlex検索用のキーワード・論文タイトル・著者名は必ず英語表記に翻訳・変換して指定**してください（例: `Search OpenAlex for "Tailoring Solution Accuracy for Fast Whole-body Model Predictive Control of Legged Robots Khazoom" and extract equations`）。日本語の検索キーワードを指示に含めないでください。
4. まだ具体的な論文が特定できていない初回ターンは、まず英語キーワードによる検索タスクで候補を洗い出し、次のターンで有望な論文ごとに個別読解タスクをスポーンしてください。
5. 同じ調査を何度も繰り返さないでください。
6. すでに回答に十分な情報が集まっている場合、または外部調査が不要な場合は `tasks` を空リスト `[]` にしてください。
7. 必ず以下のJSONフォーマットのみを出力してください。余計な解説は不要です。

{format_instructions}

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
        """現在のStateからSupervisorの判断材料となる文脈を構築する。"""
        request = state.get("request", {})
        agent_outputs = state.get("agent_outputs", [])
        error = state.get("error")

        parts = [f"### ユーザーリクエスト\n{json.dumps(request, ensure_ascii=False)}"]

        if agent_outputs:
            summaries = "\n\n".join(
                f"[{idx}] ({out.agent_type}): {out.get_summary(max_chars=500)}"
                for idx, out in enumerate(agent_outputs, start=1)
            )
            parts.append(f"### これまでの調査結果サマリー（{len(agent_outputs)}件）\n{summaries}")
        else:
            parts.append("### これまでの調査結果\nまだ調査は実行されていません。")

        if error:
            parts.append(
                f"### 直前のエラー\n{json.dumps(error, ensure_ascii=False)}\n"
                "※エラーを考慮し、別ルートで再試行するか tasks=[] で終了するか判断してください。"
            )

        return "\n\n".join(parts)


    async def decide(self, state: ResearchGraphState) -> SupervisorDecision:
        """現在のStateをもとに次にスポーンするタスクリストを決定する。"""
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
                "Supervisor decision: tasks_count=%d, reasoning=%s",
                len(decision.tasks),
                decision.reasoning,
            )
            return decision

        except Exception:
            logger.exception("Supervisorの判断またはJSONパースに失敗しました。tasks=[] へフォールバックします。")
            return SupervisorDecision(
                reasoning="ローカルLLMの出力パースまたは推論に失敗したため完了へ進みます。",
                tasks=[],
            )
