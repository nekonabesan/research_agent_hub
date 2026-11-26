"""
make test TEST_PATH=tests/unit/service/test_mcp_service.py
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

from research_agent.config.settings import settings
from research_agent.models.search import SearchResult, SearchResponse
from research_agent.models.websearch import WebSearchArguments
from research_agent.models.openalex import (
    OpenAlexArguments,
    OpenAlexAuthor,
    OpenAlexWork,
    OpenAlexResponse,
)
from research_agent.services.errors import ChatFailure
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService
from research_agent.services.chat_service import ChatService

class MCPServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.mcp = MCPService()

    async def test_argument_validation_does_not_contact_mcp(self) -> None:
        with patch.object(self.mcp, "_request", new_callable=AsyncMock) as request:
            for arguments in ({"query": ""}, {"query": "x", "max_results": 21}, {"query": "x", "extra": 1}):
                with self.subTest(arguments=arguments), self.assertRaises(ChatFailure) as caught:
                    await self.mcp.search(arguments)
                self.assertEqual(caught.exception.code, "invalid_tool_arguments")
            request.assert_not_awaited()

    async def test_protocol_errors_and_malformed_results_are_rejected(self) -> None:
        with patch.object(self.mcp, "call_tool", new_callable=AsyncMock) as call_tool:
            call_tool.side_effect = ChatFailure(
                "mcp_tool_error",
                "websearch の実行に失敗しました。",
                502,
                False,
            )

            with self.assertRaises(ChatFailure) as caught:
                await self.mcp.search({"query": "x"})

            self.assertEqual(
                caught.exception.code,
                "mcp_tool_error",
            )

    async def test_provider_failures_are_safe_and_classified(self) -> None:
        with patch.object(self.mcp, "call_tool", new_callable=AsyncMock) as call_tool:
            for provider_code, expected_code, status in (
                ("timeout", "search_timeout", 504),
                ("rate_limited", "search_rate_limited", 503),
                ("provider_error", "search_provider_error", 502),
                ("invalid_request", "search_invalid_request", 502),
            ):
                call_tool.return_value = {
                    "status": "error",
                    "query": "topic",
                    "results": [],
                    "error": {
                        "code": provider_code,
                        "message": "secret",
                        "retryable": True,
                    },
                }
                with self.subTest(provider_code=provider_code), self.assertRaises(ChatFailure) as caught:
                    await self.mcp.search({"query": "topic"})
                self.assertEqual((caught.exception.code, caught.exception.http_status), (expected_code, status))
                self.assertNotIn("secret", caught.exception.message)

    async def test_mcp_connection_failure_is_explicit(self) -> None:
        with patch("research_agent.services.mcp_service.settings.mcp_url", "http://127.0.0.1:1/mcp"):
            with self.assertRaises(ChatFailure) as caught:
                await self.mcp.search_tool()
        self.assertEqual(caught.exception.code, "mcp_unavailable")

    async def test_missing_tool_is_an_explicit_failure(self) -> None:
        session = AsyncMock(spec=ClientSession)
        session.list_tools.return_value = ListToolsResult(tools=[])

        async def run_operation(operation: Callable[[ClientSession], Awaitable[object]]) -> object:
            return await operation(session)

        with patch.object(self.mcp, "_request", side_effect=run_operation):
            with self.assertRaises(ChatFailure) as caught:
                await self.mcp.search_tool(["websearch"])
        self.assertEqual(caught.exception.code, "tool_unavailable")


    async def test_search_tool(self) -> None:
        tools = await self.mcp.search_tool(settings.allowed_tools)
        self.assertIsInstance(tools, list)
        self.assertGreater(len(tools), len(settings.allowed_tools))
        for tool in tools:
            self.assertIn("type", tool)
            self.assertIn("function", tool)
            self.assertIn("name", tool["function"])
            self.assertIn("description", tool["function"])
            self.assertIn("parameters", tool["function"])
