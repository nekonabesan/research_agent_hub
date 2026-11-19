"""
make test TEST_PATH=tests/unit/api/test_chat.py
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

from research_agent.models.websearch import SearchResponse
from research_agent.services.chat_service import ChatService
from research_agent.services.errors import ChatFailure
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService


def tool_call(name: str = "websearch", arguments: dict | None = None) -> Message:
    return Message.model_validate({
        "role": "assistant",
        "tool_calls": [{"function": {"name": name, "arguments": arguments or {"query": "topic"}}}],
    })


def search_result(results: list | None = None) -> SearchResponse:
    return SearchResponse.model_validate({
        "status": "success",
        "query": "topic",
        "results": results or [],
        "error": None,
    })

class LLMServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_llm_timeout_and_failure_are_classified(self) -> None:
        service = LLMService()
        failures = ((httpx.ReadTimeout("private"), "llm_timeout"), (RuntimeError("private"), "llm_unavailable"))
        for error, code in failures:
            with self.subTest(code=code), patch("research_agent.services.llm_service.AsyncClient") as factory:
                factory.return_value.__aenter__.return_value.chat.side_effect = error
                with self.assertRaises(ChatFailure) as caught:
                    await service.chat([Message(role="user", content="hello")], [])
                self.assertEqual(caught.exception.code, code)
                self.assertNotIn("private", caught.exception.message)

    async def test_llm_requests_do_not_block_each_other(self) -> None:
        service = LLMService()
        both_started = asyncio.Event()
        started = 0

        async def fake_chat(**kwargs: object) -> object:
            nonlocal started
            started += 1
            if started == 2:
                both_started.set()
            await asyncio.wait_for(both_started.wait(), 1)
            return ChatResponse(message=Message(role="assistant", content="ok"))

        with patch("research_agent.services.llm_service.AsyncClient") as factory:
            factory.return_value.__aenter__.return_value.chat.side_effect = fake_chat
            replies = await asyncio.gather(*(service.chat([Message(role="user", content="hi")], []) for _ in range(2)))
        self.assertEqual([reply.content for reply in replies], ["ok", "ok"])
