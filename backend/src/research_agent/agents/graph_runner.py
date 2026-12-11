import logging
import os
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph

from research_agent.agents.graph import ResearchGraph
from research_agent.agents.series.graph import SeriesResearchGraph

logger = logging.getLogger(__name__)

GraphExecutionMode = Literal["series", "parallel"]


def resolve_execution_mode(mode: str | None = None) -> GraphExecutionMode:
    """引数または環境変数 GRAPH_EXECUTION_MODE から実行モード（series / parallel）を解決する。"""
    raw = (mode or os.getenv("GRAPH_EXECUTION_MODE", "series")).strip().lower()
    if raw == "parallel":
        return "parallel"
    return "series"


class ResearchGraphRunner:
    """
    並列実行グラフ（ResearchGraph）と直列実行グラフ（SeriesResearchGraph）を
    設定や実行時モードに応じて切り替えるラッパークラス。
    """

    def __init__(
        self,
        llm: BaseChatModel,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
        mode: GraphExecutionMode | None = None,
    ) -> None:
        self.llm = llm
        self.checkpointer = checkpointer
        self.mode: GraphExecutionMode = resolve_execution_mode(mode)
        self._compiled_graph: CompiledStateGraph = self._build_and_compile()

    def _build_and_compile(self) -> CompiledStateGraph:
        """現在の mode と checkpointer に基づいてグラフを構築・コンパイルする。"""
        logger.info("Compiling research graph with execution mode: %s", self.mode)
        if self.mode == "parallel":
            return ResearchGraph(
                llm=self.llm,
                checkpointer=self.checkpointer,
            ).compile()

        return SeriesResearchGraph(
            llm=self.llm,
            checkpointer=self.checkpointer,
        ).compile()

    @property
    def graph(self) -> CompiledStateGraph:
        """コンパイル済みの LangGraph インスタンスを返す。"""
        return self._compiled_graph

    def set_checkpointer(self, checkpointer: BaseCheckpointSaver[Any] | None) -> bool:
        """チェックポインターを更新してグラフを再コンパイルする。"""
        self.checkpointer = checkpointer
        self._compiled_graph = self._build_and_compile()
        return checkpointer is not None

    def set_mode(self, mode: GraphExecutionMode) -> CompiledStateGraph:
        """実行モード（series / parallel）を動的に切り替えて再コンパイルする。"""
        self.mode = resolve_execution_mode(mode)
        self._compiled_graph = self._build_and_compile()
        return self._compiled_graph
