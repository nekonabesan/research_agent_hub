import logging
from typing import Any, Literal

from langgraph.types import Send
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver

from research_agent.agents.finalize_agent import FinalizeAgent
from research_agent.agents.research_agent import ResearchAgent
from research_agent.agents.supervisor import Supervisor
from research_agent.agents.web_agent import WebAgent
from research_agent.models.agents.state import ResearchGraphState, RouteType

logger = logging.getLogger(__name__)


class ResearchGraph:
    """Supervisor・ResearchAgent・WebAgent・FinalizeAgentを動的に連携させるグラフ。"""

    def __init__(
        self,
        llm: BaseChatModel,
        supervisor: Supervisor | None = None,
        research_agent: ResearchAgent | None = None,
        web_agent: WebAgent | None = None,
        finalize_agent: FinalizeAgent | None = None,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
    ) -> None:
        self.llm = llm
        self.supervisor_agent = supervisor or Supervisor(llm=llm)
        self.research_worker = research_agent or ResearchAgent(llm=llm)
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
        """現在の調査状況を評価し、並列スポーンするタスクリストを決定する。"""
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
        # 残予算を超えない件数までタスクを制限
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


    #def route_selector(self, state: ResearchGraphState) -> RouteType:
    #    """conditional_edges 用のルーティングセレクタ。"""
    #    raw_route = state.get("route")
    #    if raw_route in ("research", "web", "direct"):
    #        return raw_route
    #    return "direct"

    def dispatch_tasks(self, state: ResearchGraphState) -> list[Send] | Literal["finalize"]:
        """pending_tasks に基づき、タスク単位でサブエージェントを並列スポーンする。"""
        tasks = state.get("pending_tasks") or []
        if not tasks:
            return "finalize"

        sends: list[Send] = []
        for task in tasks:
            route = task.get("route")
            instruction = task.get("instruction", "")
            node_name = "research_agent" if route == "research" else "web_agent"

            # 各ワーカーに個別の instruction を持たせた State を渡してスポーン
            worker_state: ResearchGraphState = {
                **state,
                "instruction": instruction,
            }
            sends.append(Send(node_name, worker_state))

        return sends


    async def research_agent(self, state: ResearchGraphState) -> dict[str, object]:
        """学術論文調査エージェントを実行するノード。"""
        instruction = state.get("instruction", "")
        label = f"（{instruction[:30]}...）" if instruction else ""
        self._emit_stream(
            {"kind": "content", "content": f"> 学術論文を調査中{label}...\n\n"}
        )
        return await self.research_worker.run(state)


    async def web_agent(self, state: ResearchGraphState) -> dict[str, object]:
        """Web調査エージェントを実行するノード。"""
        self._emit_stream(
            {"kind": "content", "content": "> Web上の最新情報を検索しています...\n\n"}
        )
        return await self.web_worker.run(state)

    async def finalize(self, state: ResearchGraphState) -> dict[str, object]:
        """最終化エージェントを実行するノード。"""
        return await self.finalize_worker.run(state, emit_stream=self._emit_stream)

    def compile(self) -> CompiledStateGraph:
        """動的ループを持つマルチエージェントグラフをコンパイルする。"""
        graph = StateGraph(ResearchGraphState)

        graph.add_node("supervisor", self.supervisor)
        graph.add_node("research_agent", self.research_agent)
        graph.add_node("web_agent", self.web_agent)
        graph.add_node("finalize", self.finalize)

        graph.add_edge(START, "supervisor")
        graph.add_conditional_edges(
            "supervisor",
            self.dispatch_tasks,
            ["research_agent", "web_agent", "finalize"],
        )
        graph.add_edge("research_agent", "supervisor")
        graph.add_edge("web_agent", "supervisor")
        graph.add_edge("finalize", END)

        return graph.compile(checkpointer=self.checkpointer)
