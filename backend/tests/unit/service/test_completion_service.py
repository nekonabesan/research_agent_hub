"""
make test TEST_PATH=tests/unit/service/test_completion_service.py
"""
import asyncio
import json
import unittest
from collections.abc import Awaitable, Callable
from unittest.mock import AsyncMock, patch

import httpx
from mcp import ClientSession
from mcp.types import CallToolResult, ListToolsResult
from ollama import ChatResponse, Message

from research_agent.models.search import SearchResult, SearchResponse
from research_agent.models.websearch import WebSearchArguments
from research_agent.models.openalex import (
    OpenAlexArguments,
    OpenAlexAuthor,
    OpenAlexWork,
    OpenAlexResponse,
)
from research_agent.models.openai_chat import (
    ChatCompletionRequest,
    ChatMessage,
    FunctionCall,
    NamedToolChoice,
    ToolCall,
)
from research_agent.services.errors import ChatFailure
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService
from research_agent.services.chat_service import ChatService, SYSTEM_PROMPT
from research_agent.services.completion_service import CompletionService, CompletionEvent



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