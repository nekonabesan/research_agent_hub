import logging
from pathlib import Path
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel, Field

from research_agent.agents.utility.prompt import (
    extract_clean_conversation,
    load_system_prompt,
)
from research_agent.models.agents.state import ResearchGraphState

logger = logging.getLogger(__name__)


class SubTask(BaseModel):
    """直列キューに積む個別の調査タスク。"""

    route: Literal["paper_search", "paper_reader", "web"] = Field(
        description=(
            "'paper_search'（論文検索・候補リストアップ）、"
            "'paper_reader'（特定の1論文のPDF取得と数式・本文の精読）、"
            "'web'（一般Web検索）"
        )
    )
    instruction: str = Field(
        description=(
            "具体的な調査指示。"
            "paper_searchは英語キーワードを指定。"
            "paper_readerは必ず1本の対象論文タイトルとpdf_urlを明記すること。"
        )
    )


class SupervisorDecision(BaseModel):
    """Supervisorによるタスク分割・直列キュー生成の判断結果。"""

    tasks: list[SubTask] = Field(
        default_factory=list,
        description="順番に実行する個別タスクのリスト（最大3件）。調査不要なら空リスト []。",
    )


class Supervisor:
    """ローカルLLM対応の直列タスク計画型オーケストレーター。"""

    def __init__(self, llm: BaseChatModel) -> None:
        self.structured_llm = llm.with_structured_output(
            SupervisorDecision,
            method="json_mode",
        )
        prompt_dir = Path(__file__).resolve().parent.parent / "system_prompt"
        raw_prompt = load_system_prompt("supervisor.md", prompt_dir)
        parser = PydanticOutputParser(pydantic_object=SupervisorDecision)
        self.system_prompt = raw_prompt.replace(
            "{format_instructions}", parser.get_format_instructions()
        )

    def _build_context(self, state: ResearchGraphState) -> str:
        """現在のStateから判断材料を構築する。"""
        conversation = extract_clean_conversation(state.get("request", {}))
        agent_outputs = state.get("agent_outputs", [])
        error = state.get("error")

        if agent_outputs:
            summaries = "\n".join(
                f"[{idx}] ({out.agent_type}): "
                f"{out.get_summary(max_chars=2500 if out.agent_type == 'paper_search' else 1000)}"
                for idx, out in enumerate(agent_outputs, start=1)
            )
            history_section = f"### これまでの調査結果サマリー（{len(agent_outputs)}件）\n{summaries}"
        else:
            history_section = "### これまでの調査結果\n未実行"

        sections = [
            f"### ユーザーとの会話履歴\n{conversation}",
            history_section,
        ]

        if error:
            err_msg = error.get("message", str(error)) if isinstance(error, dict) else str(error)
            sections.append(
                f"### 直前のエラー\n{err_msg[:500]}\n"
                "※別ルートで再試行するか tasks=[] で終了するか判断してください。"
            )

        return "\n\n".join(sections)

    async def decide(self, state: ResearchGraphState) -> SupervisorDecision:
        """現在のStateをもとに次に実行するタスクリストを決定する。"""
        messages = [
            SystemMessage(content=self.system_prompt),
            HumanMessage(content=self._build_context(state)),
        ]
        try:
            decision: SupervisorDecision = await self.structured_llm.ainvoke(messages)
            logger.info("Series Supervisor decision: tasks_count=%d", len(decision.tasks))
            return decision
        except Exception:
            logger.exception("Supervisorの判断に失敗しました。tasks=[] へフォールバックします。")
            return SupervisorDecision(tasks=[])
