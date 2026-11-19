import asyncio
import socket
from unittest.mock import patch

import httpx
import pytest
import uvicorn
from openai import AsyncOpenAI

from research_agent.api.chat import completion_service
from research_agent.config.settings import settings
from research_agent.main import app


@pytest.mark.asyncio
async def test_openai_client_streams_from_real_llm_and_mcp() -> None:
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
            models = await client.models.list()
            assert settings.llm_model in [model.id for model in models.data]
            stream = await client.chat.completions.create(
                model=settings.llm_model,
                messages=[{"role": "user", "content": "2 + 2 = ?"}],
                stream=True,
                max_tokens=50,
                stream_options={"include_usage": True},
            )
            chunks = [chunk async for chunk in stream]
            assert any(chunk.choices and chunk.choices[0].delta.content for chunk in chunks)
            assert any(chunk.choices and chunk.choices[0].finish_reason in ("stop", "length") for chunk in chunks)
            assert chunks[-1].usage is not None
    finally:
        server.should_exit = True
        await asyncio.wait_for(task, 5)
        sock.close()


@pytest.mark.asyncio
async def test_openai_stream_executes_real_websearch() -> None:
    http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test/v1")
    async with AsyncOpenAI(api_key="test", base_url="http://test/v1", http_client=http) as client:
        with patch.object(completion_service.mcp, "search", wraps=completion_service.mcp.search) as search:
            stream = await client.chat.completions.create(
                model=settings.llm_model,
                messages=[{"role": "user", "content": "必ずwebsearchを使いFastMCPの最新情報を検索してください。"}],
                stream=True,
                max_tokens=300,
            )
            chunks = [chunk async for chunk in stream]
            assert search.await_count > 0
            assert any(chunk.choices and chunk.choices[0].delta.content for chunk in chunks)
            assert any(chunk.choices and chunk.choices[0].finish_reason in ("stop", "length") for chunk in chunks)
