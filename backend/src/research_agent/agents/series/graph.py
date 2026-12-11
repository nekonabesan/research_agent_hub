import logging
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from research_agent.agents.series.finalize_agent import FinalizeAgent
from research_agent.agents.series.paper_reader_agent import PaperReaderAgent
from research_agent.agents.series.paper_search_agent import PaperSearchAgent
from research_agent.agents.series.supervisor import Supervisor
from research_agent.agents.series.web_agent import WebAgent
from research_agent.models.agents.state import ResearchGraphState

logger = logging.getLogger(__name__)

RouteTarget = Literal[
    "paper_search_agent",
    "paper_reader_agent",
    "web_agent",
    "finalize",
]


class SeriesResearchGraph:
    """
    ローカルLLMのメモリ帯域・KVキャッシュ競合を防ぐため、
    タスクキューを1件ずつ直列実行するマルチエージェントグラフ。
    """

    def __init__(
        self,
        llm: BaseChatModel,
        supervisor: Supervisor | None = None,
        paper_search_agent: PaperSearchAgent | None = None,
        paper_reader_agent: PaperReaderAgent | None = None,
        web_agent: WebAgent | None = None,
        finalize_agent: FinalizeAgent | None = None,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
    ) -> None:
        self.llm = llm
        self.supervisor_agent = supervisor or Supervisor(llm=llm)
        self.paper_search_worker = paper_search_agent or PaperSearchAgent(llm=llm)
        self.paper_reader_worker = paper_reader_agent or PaperReaderAgent(llm=llm)
        self.web_worker = web_agent or WebAgent(llm=llm)
        self.finalize_worker = finalize_agent or FinalizeAgent(llm=llm)
        self.checkpointer = checkpointer

    def _emit_stream(self, payload: dict[str, object]) -> None:
        """LangGraphのストリームライターが有効な場合のみイベントを送出する。"""
        try:
            writer = get_stream_writer()
            writer(payload)
        except Exception:
            pass

    async def supervisor(self, state: ResearchGraphState) -> dict[str, object]:
        """現在の調査状況を評価し、直列実行するタスクリスト（pending_tasks）を決定する。"""
        budget = int(state.get("tool_budget", 0))
        if budget <= 0:
            logger.info("Tool budget exhausted. Routing to finalize.")
            return {
                "agent_type": "supervisor",
                "route": "direct",
                "pending_tasks": [],
                "current_node": "supervisor",
            }

        decision = await self.supervisor_agent.decide(state)
        tasks = decision.tasks[:budget]
        next_budget = budget - len(tasks)
        next_route = tasks[0].route if tasks else "direct"

        return {
            "agent_type": "supervisor",
            "route": next_route,
            "pending_tasks": [task.model_dump() for task in tasks],
            "tool_budget": next_budget,
            "current_node": "supervisor",
        }

    def route_next_step(self, state: ResearchGraphState) -> RouteTarget:
        """pending_tasks の先頭タスクに基づき、次の単一ノードへ直列ルーティングする。"""
        tasks = state.get("pending_tasks") or []
        if not tasks:
            return "finalize"

        route_map: dict[str, RouteTarget] = {
            "paper_search": "paper_search_agent",
            "paper_reader": "paper_reader_agent",
            "web": "web_agent",
        }
        route = str(tasks[0].get("route", ""))
        return route_map.get(route, "finalize")

    def route_after_search(
        self, state: ResearchGraphState
    ) -> Literal["supervisor", "paper_search_agent", "paper_reader_agent", "web_agent", "finalize"]:
        """
        PaperSearchAgent完了後のルーティング:
        1. pending_tasks に残タスクがあればそのまま消化する。
        2. 残タスクがなく予算が残っていれば、検索結果をもとに読解タスクを組ませるためSupervisorへ戻す。
        3. エラー発生時や予算切れの場合はFinalizeへ進む。
        """
        if state.get("pending_tasks"):
            return self.route_next_step(state)

        if state.get("error") or int(state.get("tool_budget", 0)) <= 0:
            return "finalize"

        return "supervisor"

    def _get_current_instruction(self, state: ResearchGraphState) -> str:
        """pending_tasksの先頭、またはstateから今回の指示文字列を取得する。"""
        tasks = state.get("pending_tasks") or []
        if tasks:
            return str(tasks[0].get("instruction", ""))
        return str(state.get("instruction", ""))

    async def paper_search_agent(self, state: ResearchGraphState) -> dict[str, object]:
        """論文検索・候補リストアップエージェントを直列実行するノード。"""
        instruction = self._get_current_instruction(state)
        label = f"（{instruction[:30]}...）" if instruction else ""
        self._emit_stream(
            {"kind": "content", "content": f"> 学術論文の候補を検索中{label}...\n\n"}
        )
        return await self.paper_search_worker.run({**state, "instruction": instruction})

    async def paper_reader_agent(self, state: ResearchGraphState) -> dict[str, object]:
        """1論文精読サブエージェントを直列実行するノード。"""
        instruction = self._get_current_instruction(state)
        label = f"（{instruction[:30]}...）" if instruction else ""
        self._emit_stream(
            {"kind": "content", "content": f"> 論文本文を取得・精読中{label}...\n\n"}
        )
        return await self.paper_reader_worker.run({**state, "instruction": instruction})

    async def web_agent(self, state: ResearchGraphState) -> dict[str, object]:
        """Web調査エージェントを直列実行するノード。"""
        instruction = self._get_current_instruction(state)
        label = f"（{instruction[:25]}...）" if instruction else ""
        self._emit_stream(
            {"kind": "content", "content": f"> Web上の最新情報を検索しています{label}...\n\n"}
        )
        return await self.web_worker.run({**state, "instruction": instruction})

    async def finalize(self, state: ResearchGraphState) -> dict[str, object]:
        """最終化エージェントを実行するノード。"""
        return await self.finalize_worker.run(state, emit_stream=self._emit_stream)

    def compile(self) -> CompiledStateGraph:
        """完全直列パイプラインのマルチエージェントグラフをコンパイルする。"""
        graph = StateGraph(ResearchGraphState)
        next_targets: list[RouteTarget] = [
            "paper_search_agent",
            "paper_reader_agent",
            "web_agent",
            "finalize",
        ]

        graph.add_node("supervisor", self.supervisor)
        graph.add_node("paper_search_agent", self.paper_search_agent)
        graph.add_node("paper_reader_agent", self.paper_reader_agent)
        graph.add_node("web_agent", self.web_agent)
        graph.add_node("finalize", self.finalize)

        graph.add_edge(START, "supervisor")
        graph.add_conditional_edges("supervisor", self.route_next_step, next_targets)
        graph.add_conditional_edges(
            "paper_search_agent",
            self.route_after_search,
            ["supervisor", *next_targets],
        )
        graph.add_conditional_edges("paper_reader_agent", self.route_next_step, next_targets)
        graph.add_conditional_edges("web_agent", self.route_next_step, next_targets)
        graph.add_edge("finalize", END)

        return graph.compile(checkpointer=self.checkpointer)
