"""
make test TEST_PATH=tests/unit/service/test_completion_service.py
"""
import asyncio
import json
import unittest
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from mcp import ClientSession
from mcp.types import CallToolResult, ListToolsResult
from ollama import ChatResponse, Message

from research_agent.models.openai_chat import (
    ChatCompletionRequest,
    ChatMessage,
    FunctionCall,
    NamedToolChoice,
    ToolCall,
)
from research_agent.models.openalex import (
    OpenAlexArguments,
    OpenAlexAuthor,
    OpenAlexResponse,
    OpenAlexWork,
)
from research_agent.models.search import SearchResponse, SearchResult
from research_agent.models.websearch import WebSearchArguments
from research_agent.services.chat_service import SYSTEM_PROMPT, ChatService
from research_agent.services.completion_service import (
    CompletionEvent,
    CompletionService,
)
from research_agent.services.errors import ChatFailure
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService


class FakeCompiledGraph:
    """CompiledGraphProtocol を満たすテスト用ダミーグラフ"""

    def __init__(self, chunks: list[tuple[str, dict[str, Any]]]) -> None:
        self.chunks = chunks
        self.last_input: dict[str, Any] | None = None
        self.last_config: dict[str, Any] | None = None

    async def astream(
        self,
        input: dict[str, Any],
        config: dict[str, Any] | None = None,
        *,
        stream_mode: str | list[str] = "values",
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        self.last_input = input
        self.last_config = config
        for chunk in self.chunks:
            yield chunk


class CompletionServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.llm = AsyncMock(spec=LLMService)
        self.mcp = AsyncMock(spec=MCPService)
        self.chat = AsyncMock(spec=ChatService)
        self.mcp.search_tool.return_value = []
        self.contexts = AsyncMock()
        self.service = CompletionService(
            llm=self.llm,
            mcp=self.mcp,
            contexts=self.contexts,
        )

    async def test_prepare(self):
        # テスト用のリクエストを作成
        request = AsyncMock(spec=ChatCompletionRequest)
        request.model = "test-model"
        request.messages = []
        request.tools = []
        request.tool_choice = "none"

        # prepare メソッドを呼び出し
        messages, tools = await self.service.prepare(request)

        # 結果の型を確認
        self.assertIsInstance(messages, list)
        self.assertIsInstance(tools, list)
        # ツールのリストが空であることを確認
        self.assertEqual(tools, [])
        # メッセージのリストがシステムメッセージのみであることを確認
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].role, "system")
        self.assertEqual(messages[0].content, SYSTEM_PROMPT)

    async def test_complete(self):
        request = AsyncMock(spec=ChatCompletionRequest)
        request.model = "test-model"
        request.messages = []
        request.stream = False
        request.tools = []
        request.tool_choice = "none"
        request.temperature = None
        request.top_p = None
        request.seed = None
        request.stop = None
        request.max_completion_tokens = None
        request.max_tokens = None
        messages, tools = await self.service.prepare(request)
        # LLMの応答をモック
        self.llm.respond.return_value = ChatResponse(
            message=Message(role="assistant", content="test"),
            done=True,
            done_reason="completed",
        )
        # complete メソッドを呼び出してイベントを収集
        events = []
        async for event in self.service.complete(request, messages, tools):
            events.append(event)
        # 補完イベントが正しく生成されていることを確認
        self.assertTrue(any(e.kind == "content" for e in events))
        self.assertTrue(any(e.kind == "finish" for e in events))
        # 補完イベントの内容を確認
        content_event = next(e for e in events if e.kind == "content")
        self.assertEqual(content_event.content, "test")
        finish_event = next(e for e in events if e.kind == "finish")
        self.assertIsNotNone(finish_event)
        self.assertTrue(all(isinstance(e, CompletionEvent) for e in events))

    async def test_execute_graph_fallback_when_graph_is_none(self):
        """self.graph が None の場合は従来の complete() にフォールバックする"""
        request = ChatCompletionRequest(
            model="test-model", 
            messages=[ChatMessage(
                role="user", 
                content="hello"
            )]
        )
        messages = [Message(role="user", content="hello")]
        tools: list[dict[str, object]] = []

        self.llm.respond.return_value = ChatResponse(
            message=Message(role="assistant", content="fallback-response"),
            done=True,
            done_reason="completed",
        )

        events = [
            event
            async for event in self.service.execute_graph(
                request, messages, tools, thread_id="thread-1"
            )
        ]

        self.assertTrue(
            any(e.kind == "content" and e.content == "fallback-response" for e in events)
        )
        self.assertTrue(any(e.kind == "finish" for e in events))

    async def test_execute_graph_streams_custom_events(self):
        """LangGraph の custom ストリームがリアルタイムに CompletionEvent へ変換される"""
        fake_graph = FakeCompiledGraph(
            chunks=[
                ("custom", {"kind": "content", "content": "hello ", "calls": [], "usage": None}),
                ("custom", {"kind": "content", "content": "world", "calls": [], "usage": None}),
                ("custom", {"kind": "finish", "content": "", "calls": [], "usage": {"total_tokens": 10}}),
                ("values", {"events": [], "error": None}),
            ]
        )
        self.service.graph = fake_graph

        request = ChatCompletionRequest(
            model="test-model", 
            messages=[ChatMessage(
                role="user", 
                content="hello"
            )]
        )
        messages = [Message(role="user", content="hi")]

        events = [
            event
            async for event in self.service.execute_graph(
                request, messages, [], thread_id="thread-123"
            )
        ]

        self.assertEqual(len(events), 3)
        self.assertEqual(events[0], CompletionEvent(kind="content", content="hello ", calls=[], usage=None))
        self.assertEqual(events[1], CompletionEvent(kind="content", content="world", calls=[], usage=None))
        self.assertEqual(events[2].kind, "finish")
        self.assertEqual(events[2].usage, {"total_tokens": 10})
        self.assertEqual(
            fake_graph.last_config,
            {"configurable": {"thread_id": "thread-123"}},
        )

    async def test_execute_graph_raises_chat_failure_on_state_error(self):
        """最終ステートに error が含まれる場合は ChatFailure を送出する"""
        fake_graph = FakeCompiledGraph(
            chunks=[
                (
                    "values",
                    {
                        "events": [],
                        "error": {
                            "code": "upstream_error",
                            "message": "処理に失敗しました",
                            "status": 502,
                            "retryable": False,
                        },
                    },
                ),
            ]
        )
        self.service.graph = fake_graph

        request = ChatCompletionRequest(
            model="test-model", 
            messages=[ChatMessage(
                role="user", 
                content="hello"
            )]
        )
        messages = [Message(role="user", content="hi")]

        with self.assertRaises(ChatFailure) as ctx:
            async for _ in self.service.execute_graph(
                request, messages, [], thread_id="thread-err"
            ):
                pass

        self.assertEqual(ctx.exception.code, "upstream_error")
        self.assertEqual(ctx.exception.http_status, 502)
        self.assertFalse(ctx.exception.retryable)

    async def test_graph_runner_writes_stream_and_returns_events(self):
        """_graph_runner が writer への即時送出と全イベント返却の両方を行う"""
        mock_writer = MagicMock()
        request = ChatCompletionRequest(
            model="test-model", 
            messages=[ChatMessage(
                role="user", 
                content="hello"
            )]
        )
        graph_request = {
            "completion": request.model_dump(exclude_none=True),
            "messages": [{"role": "user", "content": "ping"}],
            "tools": [],
        }

        self.llm.respond.return_value = ChatResponse(
            message=Message(role="assistant", content="pong"),
            done=True,
            done_reason="completed",
        )

        with patch(
            "research_agent.services.completion_service.get_stream_writer",
            return_value=mock_writer,
        ):
            result = await self.service._graph_runner(graph_request)

        self.assertIsNone(result["error"])
        events = result["events"]
        self.assertIsInstance(events, list)
        self.assertTrue(len(events) >= 2)
        # writer がイベント数と同じ回数だけ呼ばれていることを確認
        self.assertEqual(mock_writer.call_count, len(events))

    def test_set_checkpointer_none_disables_graph(self):
        """checkpointer に None を渡すと graph が None にリセットされる"""
        self.service.graph = FakeCompiledGraph(chunks=[])
        connected = self.service.set_checkpointer(None)

        self.assertFalse(connected)
        self.assertIsNone(self.service.graph)
