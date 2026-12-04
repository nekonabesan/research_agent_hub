import logging
from typing import Any

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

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
        """現在の調査状況を評価し、次のルートを動的に決定する。"""
        budget = int(state.get("tool_budget", 0))
        if budget <= 0:
            logger.info("Tool budget exhausted. Routing to direct/finalize.")
            return {
                "agent_type": "supervisor",
                "route": "direct",
                "current_node": "supervisor",
            }

        decision = await self.supervisor_agent.decide(state)
        next_route = decision.next_route
        next_budget = budget - 1 if next_route in ("research", "web") else budget

        return {
            "agent_type": "supervisor",
            "route": next_route,
            "instruction": decision.instruction,
            "tool_budget": next_budget,
            "current_node": "supervisor",
        }

    def route_selector(self, state: ResearchGraphState) -> RouteType:
        """conditional_edges 用のルーティングセレクタ。"""
        raw_route = state.get("route")
        if raw_route in ("research", "web", "direct"):
            return raw_route
        return "direct"

    async def research_agent(self, state: ResearchGraphState) -> dict[str, object]:
        """学術論文調査エージェントを実行するノード。"""
        self._emit_stream(
            {"kind": "content", "content": "> 学術論文データベースを検索・分析しています...\n\n"}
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
            self.route_selector,
            {
                "research": "research_agent",
                "web": "web_agent",
                "direct": "finalize",
            },
        )
        graph.add_edge("research_agent", "supervisor")
        graph.add_edge("web_agent", "supervisor")
        graph.add_edge("finalize", END)

        return graph.compile(checkpointer=self.checkpointer)
