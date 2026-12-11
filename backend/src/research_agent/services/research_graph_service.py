import logging
from collections.abc import AsyncGenerator
from typing import Any

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from ollama import Message

from research_agent.agents.graph_runner import (
    GraphExecutionMode,
    ResearchGraphRunner,
)
from research_agent.models.agents.state import ResearchGraphState
from research_agent.models.openai_chat import ChatCompletionRequest, ToolCall
from research_agent.services.completion_service import CompletionEvent
from research_agent.services.errors import ChatFailure

logger = logging.getLogger(__name__)


class ResearchGraphService:
    """LangGraph（マルチエージェント）の実行とSSEイベント変換を担うサービス。"""

    def __init__(
        self,
        llm: BaseChatModel,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
        default_tool_budget: int = 3,
        execution_mode: GraphExecutionMode | None = None,
    ) -> None:
        self.llm = llm
        self.checkpointer = checkpointer
        self.default_tool_budget = default_tool_budget
        self.runner = ResearchGraphRunner(
            llm=self.llm,
            checkpointer=self.checkpointer,
            mode=execution_mode,
        )
        self.graph = self.runner.graph

    def set_checkpointer(
        self,
        checkpointer: BaseCheckpointSaver[Any] | None,
    ) -> bool:
        """FastAPIのlifespanで作成されたSaverを接続してグラフを再コンパイルする。"""
        self.checkpointer = checkpointer
        connected = self.runner.set_checkpointer(checkpointer)
        self.graph = self.runner.graph
        return connected

    def set_execution_mode(self, mode: GraphExecutionMode) -> None:
        """実行モード（series / parallel）を切り替えてグラフを再コンパイルする。"""
        self.graph = self.runner.set_mode(mode)

    async def execute(
        self,
        completion: ChatCompletionRequest,
        messages: list[Message],
        tools: list[dict[str, object]],
        thread_id: str,
    ) -> AsyncGenerator[CompletionEvent, None]:
        """
        マルチエージェントグラフを実行し、ストリームイベントを CompletionEvent として逐次返す。
        """
        initial_state: ResearchGraphState = {
            "request": {
                "completion": completion.model_dump(exclude_none=True),
                "messages": [m.model_dump(exclude_none=True) for m in messages],
                "tools": tools,
            },
            "events": [],
            "error": None,
            "agent_type": "supervisor",
            "current_node": "start",
            "route": "direct",
            "tool_budget": self.default_tool_budget,
            "agent_outputs": [],
        }

        config = {"configurable": {"thread_id": thread_id}}
        final_state: dict[str, Any] | None = None

        async for mode, chunk in self.graph.astream(
            initial_state,
            config=config,
            stream_mode=["custom", "values"],
        ):
            if mode == "custom" and isinstance(chunk, dict):
                event = self._to_completion_event(chunk)
                if event is not None:
                    yield event
            elif mode == "values" and isinstance(chunk, dict):
                final_state = chunk

        # グラフ終了時に未処理のエラーが残っている場合は ChatFailure を送出
        if final_state and isinstance(final_state.get("error"), dict):
            err = final_state["error"]
            raise ChatFailure(
                code=str(err.get("code", "graph_execution_error")),
                message=str(err.get("message", "マルチエージェント処理中にエラーが発生しました。")),
                http_status=int(err.get("status", 500)),
                retryable=bool(err.get("retryable", False)),
            )

    def _to_completion_event(self, item: dict[str, object]) -> CompletionEvent | None:
        """customストリームの辞書チャンクを CompletionEvent へ変換する。"""
        kind = item.get("kind")
        if kind not in {"content", "tools", "finish"}:
            return None

        raw_calls = item.get("calls")
        calls = (
            [ToolCall.model_validate(c) for c in raw_calls if isinstance(c, dict)]
            if isinstance(raw_calls, list)
            else None
        )
        return CompletionEvent(
            kind=kind,
            content=str(item.get("content", "")),
            calls=calls,
            usage=item.get("usage") if isinstance(item.get("usage"), dict) else None,
        )
