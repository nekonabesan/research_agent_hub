import asyncio
import socket
import unittest
from unittest.mock import AsyncMock, patch

import httpx
import uvicorn
from mcp.server.fastmcp import FastMCP
from ollama import Message

from research_agent.main import app
from research_agent.models.websearch import SearchResponse
from research_agent.services.chat_service import ChatService
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService


class MCPIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.search_status = "success"
        self.search_delay = 0.0
        self.queries: list[str] = []
        server = FastMCP("integration-test")

        @server.tool()
        async def websearch(query: str) -> SearchResponse:
            self.queries.append(query)
            if self.search_delay:
                await asyncio.sleep(self.search_delay)
            if self.search_status == "error":
                return SearchResponse.model_validate({
                    "status": "error",
                    "query": query,
                    "results": [],
                    "error": {"code": "rate_limited", "message": "private", "retryable": True},
                })
            return SearchResponse.model_validate({
                "status": "success",
                "query": query,
                "results": [{"title": "Source", "url": "https://example.com/", "snippet": "Evidence"}],
                "error": None,
            })

        @server.tool()
        def forbidden_tool() -> str:
            return "must not be exposed"

        # 固定ポートを占有せず、実際のStreamable HTTPをループバック上で検証する。
        self.socket = socket.socket()
        self.socket.bind(("127.0.0.1", 0))
        self.socket.listen()
        port = self.socket.getsockname()[1]
        self.server = uvicorn.Server(uvicorn.Config(server.streamable_http_app(), log_level="error"))
        self.task = asyncio.create_task(self.server.serve(sockets=[self.socket]))
        for _ in range(100):
            if self.server.started:
                break
            if self.task.done():
                await self.task
            await asyncio.sleep(0.01)
        else:
            self.task.cancel()
            raise RuntimeError("test MCP server did not start")
        self.url_patch = patch("research_agent.services.mcp_service.settings.mcp_url", f"http://127.0.0.1:{port}/mcp")
        self.url_patch.start()
        self.llm = AsyncMock(spec=LLMService)
        self.llm.chat.side_effect = [
            Message.model_validate({
                "role": "assistant",
                "tool_calls": [{"function": {"name": "websearch", "arguments": {"query": "topic"}}}],
            }),
            Message(role="assistant", content="結果 https://example.com/"),
        ]
        self.chat_patch = patch("research_agent.api.chat.chat_service", ChatService(self.llm, MCPService()))
        self.chat_patch.start()

    async def asyncTearDown(self) -> None:
        self.chat_patch.stop()
        self.url_patch.stop()
        self.server.should_exit = True
        await asyncio.wait_for(self.task, 5)
        self.socket.close()

    async def test_chat_calls_real_mcp_protocol_and_returns_answer(self) -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/chat", json={"message": "search topic"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["response"], "結果 https://example.com/")
        self.assertEqual(self.queries, ["topic"])
        tools = self.llm.chat.await_args_list[0].args[1]
        self.assertEqual([tool["function"]["name"] for tool in tools], ["websearch"])
        messages = self.llm.chat.await_args_list[1].args[0]
        self.assertIn("https://example.com/", messages[-1].content)

    async def test_provider_failure_stops_answer_generation(self) -> None:
        self.search_status = "error"
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/chat", json={"message": "search topic"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "search_rate_limited")
        self.assertNotIn("private", response.text)
        self.assertEqual(self.llm.chat.await_count, 1)

    async def test_mcp_timeout_is_a_gateway_timeout(self) -> None:
        self.search_delay = 0.3
        with patch("research_agent.services.mcp_service.settings.mcp_timeout_seconds", 0.1):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post("/chat", json={"message": "search topic"})
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["error"]["code"], "mcp_timeout")
        self.assertEqual(self.llm.chat.await_count, 1)
