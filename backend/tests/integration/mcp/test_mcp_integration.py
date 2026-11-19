import asyncio
import socket
import unittest
import uuid
from unittest.mock import AsyncMock, patch

import httpx
import uvicorn
from mcp.server.fastmcp import FastMCP
from ollama import ChatResponse, Message
from openai import AsyncOpenAI
from redis.asyncio import Redis

from research_agent.config.settings import settings
from research_agent.main import app
from research_agent.models.openai_chat import ChatMessage, FunctionCall, ToolCall
from research_agent.models.websearch import SearchResponse
from research_agent.services.completion_service import CompletionService
from research_agent.services.errors import ChatFailure
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService
from research_agent.services.tool_context import ToolContextStore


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
        self.llm.respond.side_effect = [
            ChatResponse(message=Message.model_validate({
                "role": "assistant",
                "tool_calls": [{"function": {"name": "websearch", "arguments": {"query": "topic"}}}],
            })),
            ChatResponse(message=Message(role="assistant", content="結果 https://example.com/")),
        ]
        self.chat_patch = patch(
            "research_agent.api.chat.completion_service",
            CompletionService(self.llm, MCPService(), ToolContextStore()),
        )
        self.chat_patch.start()

    async def asyncTearDown(self) -> None:
        self.chat_patch.stop()
        self.url_patch.stop()
        self.server.should_exit = True
        await asyncio.wait_for(self.task, 5)
        self.socket.close()

    async def test_chat_calls_real_mcp_protocol_and_returns_answer(self) -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/v1/chat/completions", json={
                "model": settings.llm_model, "messages": [{"role": "user", "content": "search topic"}],
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["choices"][0]["message"]["content"], "結果 https://example.com/")
        self.assertEqual(self.queries, ["topic"])
        tools = self.llm.respond.await_args_list[0].args[1]
        self.assertEqual([tool["function"]["name"] for tool in tools], ["websearch"])
        messages = self.llm.respond.await_args_list[1].args[0]
        self.assertIn("https://example.com/", messages[-1].content)

    async def test_provider_failure_stops_answer_generation(self) -> None:
        self.search_status = "error"
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/v1/chat/completions", json={
                "model": settings.llm_model, "messages": [{"role": "user", "content": "search topic"}],
            })
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "search_rate_limited")
        self.assertNotIn("private", response.text)
        self.assertEqual(self.llm.respond.await_count, 1)

    async def test_mcp_timeout_is_a_gateway_timeout(self) -> None:
        self.search_delay = 0.3
        with patch("research_agent.services.mcp_service.settings.mcp_timeout_seconds", 0.1):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post("/v1/chat/completions", json={
                    "model": settings.llm_model, "messages": [{"role": "user", "content": "search topic"}],
                })
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["error"]["code"], "mcp_timeout")
        self.assertEqual(self.llm.respond.await_count, 1)

    async def test_openai_sdk_over_http_with_real_mcp(self) -> None:
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            for _ in range(100):
                if server.started:
                    break
                if task.done():
                    await task
                await asyncio.sleep(0.01)
            else:
                raise RuntimeError("test API server did not start")
            async with AsyncOpenAI(api_key="test", base_url=f"http://127.0.0.1:{port}/v1") as client:
                result = await client.chat.completions.create(
                    model=settings.llm_model, messages=[{"role": "user", "content": "search topic"}]
                )
                self.assertEqual(result.choices[0].message.content, "結果 https://example.com/")
                self.assertEqual(self.queries, ["topic"])
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, 5)
            sock.close()

    async def test_redis_context_round_trip_and_history_validation(self) -> None:
        token = f"r{uuid.uuid4().hex}"
        prefix = [ChatMessage(role="user", content="search")]
        calls = [ToolCall(id=f"call_{token}_0", type="function", function=FunctionCall(name="lookup", arguments="{}"))]
        store = ToolContextStore()
        try:
            await store.save(prefix, calls, [Message(role="tool", tool_name="websearch", content="result")])
            loaded = await store.load(prefix, calls)
            self.assertEqual(loaded[0].content, "result")
            with self.assertRaises(ChatFailure) as caught:
                await store.load([ChatMessage(role="user", content="modified")], calls)
            self.assertEqual(caught.exception.code, "invalid_tool_history")
        finally:
            async with Redis.from_url(settings.redis_url, decode_responses=True) as redis:
                await redis.delete(f"chat-tool-context:{token}")

    async def test_mcp_and_client_tools_resume_with_real_redis(self) -> None:
        self.llm.respond.side_effect = [
            ChatResponse(message=Message.model_validate({
                "role": "assistant", "tool_calls": [
                    {"function": {"name": "websearch", "arguments": {"query": "topic"}}},
                    {"function": {"name": "lookup", "arguments": {"id": 1}}},
                ],
            })),
            ChatResponse(message=Message(role="assistant", content="combined")),
        ]
        transport = httpx.ASGITransport(app=app)
        http = httpx.AsyncClient(transport=transport, base_url="http://test/v1")
        token = None
        try:
            async with AsyncOpenAI(api_key="test", base_url="http://test/v1", http_client=http) as client:
                tools = [{"type": "function", "function": {"name": "lookup", "parameters": {"type": "object"}}}]
                messages = [{"role": "user", "content": "search and look up"}]
                first = await client.chat.completions.create(model=settings.llm_model, messages=messages, tools=tools)
                call = first.choices[0].message.tool_calls[0]
                token = call.id.split("_")[1]
                messages.extend([
                    {"role": "assistant", "content": None, "tool_calls": [call.model_dump()]},
                    {"role": "tool", "tool_call_id": call.id, "content": "client result"},
                ])
                second = await client.chat.completions.create(model=settings.llm_model, messages=messages, tools=tools)
                self.assertEqual(second.choices[0].message.content, "combined")
                llm_messages = self.llm.respond.await_args_list[1].args[0]
                self.assertIn("https://example.com/", llm_messages[3].content)
                self.assertEqual(llm_messages[-1].content, "client result")
        finally:
            if token:
                async with Redis.from_url(settings.redis_url, decode_responses=True) as redis:
                    await redis.delete(f"chat-tool-context:{token}")
