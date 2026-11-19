import asyncio
import json
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock

import httpx
import pytest
from ollama import ChatResponse, Message
from openai import APIError, AsyncOpenAI

from research_agent.config.settings import settings
from research_agent.main import app
from research_agent.models.openai_chat import ChatCompletionRequest
from research_agent.models.websearch import SearchResponse
from research_agent.services.completion_service import CompletionService
from research_agent.services.errors import ChatFailure
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService
from research_agent.services.tool_context import ToolContextStore


def response(
    content: str | None = None, calls: list[tuple[str, dict]] | None = None, done: bool = True
) -> ChatResponse:
    return ChatResponse(done=done, message=Message.model_validate({
        "role": "assistant",
        "content": content,
        "tool_calls": [{"function": {"name": name, "arguments": arguments}} for name, arguments in calls or []],
    }))


@pytest.fixture
def dependencies(monkeypatch: pytest.MonkeyPatch) -> tuple[AsyncMock, AsyncMock, AsyncMock, CompletionService]:
    llm = AsyncMock(spec=LLMService)
    mcp = AsyncMock(spec=MCPService)
    contexts = AsyncMock(spec=ToolContextStore)
    mcp.search_tool.return_value = {"type": "function", "function": {"name": "websearch"}}
    service = CompletionService(llm, mcp, contexts)
    monkeypatch.setattr("research_agent.api.chat.completion_service", service)
    return llm, mcp, contexts, service


@pytest.fixture
async def client() -> AsyncOpenAI:
    http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test/v1")
    async with AsyncOpenAI(api_key="test", base_url="http://test/v1", http_client=http) as api:
        yield api


@pytest.mark.asyncio
async def test_official_client_models_history_and_options(
    dependencies: tuple[AsyncMock, AsyncMock, AsyncMock, CompletionService], client: AsyncOpenAI
) -> None:
    llm, _, _, _ = dependencies
    llm.respond.return_value = response("answer")
    models = await client.models.list()
    assert [model.id for model in models.data] == [settings.llm_model]
    result = await client.chat.completions.create(
        model=settings.llm_model,
        messages=[
            {"role": "user", "content": "first"},
            {"role": "assistant", "content": "previous"},
            {"role": "user", "content": "next"},
        ],
        temperature=0.7,
        max_tokens=50,
    )
    assert result.choices[0].message.content == "answer"
    assert result.choices[0].finish_reason == "stop"
    messages, _, options = llm.respond.await_args.args
    assert [message.content for message in messages[1:]] == ["first", "previous", "next"]
    assert options == {"temperature": 0.7, "num_predict": 50}


@pytest.mark.asyncio
async def test_standard_stream_client_and_incremental_generation(
    dependencies: tuple[AsyncMock, AsyncMock, AsyncMock, CompletionService], client: AsyncOpenAI
) -> None:
    llm, _, _, service = dependencies
    gate = asyncio.Event()

    async def stream(*args: object) -> AsyncIterator[ChatResponse]:
        yield response("first", done=False)
        await gate.wait()
        yield response("second")

    llm.stream = stream
    request = ChatCompletionRequest(
        model=settings.llm_model, messages=[{"role": "user", "content": "hello"}], stream=True
    )
    messages, tools = await service.prepare(request)
    events = service.complete(request, messages, tools)
    first = await asyncio.wait_for(anext(events), 1)
    assert (first.kind, first.content) == ("content", "first")
    gate.set()
    assert (await anext(events)).content == "second"
    assert (await anext(events)).content == "stop"
    await events.aclose()

    chunks = await client.chat.completions.create(
        model=settings.llm_model, messages=[{"role": "user", "content": "hello"}], stream=True
    )
    items = [chunk async for chunk in chunks]
    assert "".join(item.choices[0].delta.content or "" for item in items) == "firstsecond"
    assert items[-1].choices[0].finish_reason == "stop"


@pytest.mark.asyncio
async def test_internal_and_client_tools_resume_with_original_context(
    dependencies: tuple[AsyncMock, AsyncMock, AsyncMock, CompletionService], client: AsyncOpenAI
) -> None:
    llm, mcp, contexts, _ = dependencies
    llm.respond.side_effect = [
        response(calls=[("websearch", {"query": "topic"}), ("lookup", {"id": 1})]),
        response("combined answer"),
    ]
    mcp.search.return_value = SearchResponse.model_validate({
        "status": "success", "query": "topic", "error": None,
        "results": [{"title": "Source", "url": "https://example.com/", "snippet": "Evidence"}],
    })
    tools = [{"type": "function", "function": {"name": "lookup", "parameters": {"type": "object"}}}]
    initial = [{"role": "user", "content": "search and lookup"}]
    first = await client.chat.completions.create(model=settings.llm_model, messages=initial, tools=tools)
    call = first.choices[0].message.tool_calls[0]
    assert call.function.name == "lookup"
    assert first.choices[0].finish_reason == "tool_calls"
    mcp.search.assert_awaited_once_with({"query": "topic"})
    stored = contexts.save.await_args.args[2]
    assert "Evidence" in stored[-1].content
    contexts.load.return_value = stored
    history = initial + [
        {"role": "assistant", "content": None, "tool_calls": [call.model_dump()]},
        {"role": "tool", "tool_call_id": call.id, "content": "lookup result"},
    ]
    second = await client.chat.completions.create(model=settings.llm_model, messages=history, tools=tools)
    assert second.choices[0].message.content == "combined answer"
    messages = llm.respond.await_args_list[1].args[0]
    assert [item.role for item in messages] == ["system", "user", "assistant", "tool", "assistant", "tool"]
    assert "Evidence" in messages[3].content
    assert messages[-1].tool_name == "lookup"


@pytest.mark.asyncio
async def test_request_validation_and_upstream_errors(
    dependencies: tuple[AsyncMock, AsyncMock, AsyncMock, CompletionService]
) -> None:
    llm, mcp, _, _ = dependencies
    transport = httpx.ASGITransport(app=app)
    base = {"model": settings.llm_model, "messages": [{"role": "user", "content": "hi"}]}
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.post("/chat", json={"message": "hi"})).status_code == 404
        assert (await client.post("/v1/chat/completions", json={**base, "model": "missing"})).status_code == 404
        unsupported = await client.post("/v1/chat/completions", json={
            **base, "response_format": {"type": "json_object"},
        })
        assert unsupported.status_code == 400
        assert unsupported.json()["error"]["param"] == "response_format"
        assert "requestBody" in (await client.get("/openapi.json")).json()["paths"]["/v1/chat/completions"]["post"]
        assert (await client.post("/v1/chat/completions", json={
            **base, "tools": [{"type": "function", "function": {"name": "websearch"}}],
        })).status_code == 400
        mcp.search_tool.side_effect = ChatFailure("mcp_timeout", "timeout", 504, True)
        error = await client.post("/v1/chat/completions", json=base)
        assert error.status_code == 504
        assert error.json()["error"]["code"] == "mcp_timeout"
        mcp.search_tool.side_effect = None
        llm.respond.return_value = response("not a tool")
        error = await client.post("/v1/chat/completions", json={
            **base, "tools": [{"type": "function", "function": {"name": "lookup"}}], "tool_choice": "required",
        })
        assert error.status_code == 502
        assert error.json()["error"]["code"] == "tool_choice_not_honored"


@pytest.mark.asyncio
async def test_streamed_tool_calls_and_error_after_first_token(
    dependencies: tuple[AsyncMock, AsyncMock, AsyncMock, CompletionService], client: AsyncOpenAI
) -> None:
    llm, _, _, _ = dependencies

    async def tool_stream(*args: object) -> AsyncIterator[ChatResponse]:
        yield response(calls=[("lookup", {"id": 1})])

    llm.stream = tool_stream
    stream = await client.chat.completions.create(
        model=settings.llm_model,
        messages=[{"role": "user", "content": "lookup"}],
        tools=[{"type": "function", "function": {"name": "lookup", "parameters": {"type": "object"}}}],
        stream=True,
    )
    items = [chunk async for chunk in stream]
    call = next(item.choices[0].delta.tool_calls[0] for item in items if item.choices[0].delta.tool_calls)
    assert call.function.name == "lookup"
    assert json.loads(call.function.arguments) == {"id": 1}
    assert items[-1].choices[0].finish_reason == "tool_calls"

    async def broken_stream(*args: object) -> AsyncIterator[ChatResponse]:
        yield response("partial", done=False)
        raise ChatFailure("llm_timeout", "timeout", 504, True)

    llm.stream = broken_stream
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
        result = await http.post("/v1/chat/completions", json={
            "model": settings.llm_model, "messages": [{"role": "user", "content": "hello"}], "stream": True,
        })
    assert '"content": "partial"' in result.text
    assert '"code": "llm_timeout"' in result.text
    assert "[DONE]" not in result.text
    broken = await client.chat.completions.create(
        model=settings.llm_model, messages=[{"role": "user", "content": "hello"}], stream=True
    )
    with pytest.raises(APIError):
        _ = [chunk async for chunk in broken]

    async def incomplete_stream(*args: object) -> AsyncIterator[ChatResponse]:
        yield response("partial", done=False)

    llm.stream = incomplete_stream
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
        result = await http.post("/v1/chat/completions", json={
            "model": settings.llm_model, "messages": [{"role": "user", "content": "hello"}], "stream": True,
        })
    assert '"code": "llm_invalid_response"' in result.text
    assert "[DONE]" not in result.text


@pytest.mark.asyncio
async def test_usage_and_invalid_tool_histories(
    dependencies: tuple[AsyncMock, AsyncMock, AsyncMock, CompletionService], client: AsyncOpenAI
) -> None:
    llm, _, _, _ = dependencies

    async def stream(*args: object) -> AsyncIterator[ChatResponse]:
        yield ChatResponse(
            done=True, message=Message(role="assistant", content="ok"), prompt_eval_count=4, eval_count=2
        )

    llm.stream = stream
    chunks = await client.chat.completions.create(
        model=settings.llm_model, messages=[{"role": "user", "content": "hi"}],
        stream=True, stream_options={"include_usage": True},
    )
    items = [chunk async for chunk in chunks]
    assert items[-1].choices == []
    assert items[-1].usage.total_tokens == 6

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
        result = await http.post("/v1/chat/completions", json={
            "model": settings.llm_model,
            "messages": [{"role": "tool", "tool_call_id": "missing", "content": "result"}],
        })
    assert result.status_code == 400
    assert result.json()["error"]["code"] == "invalid_tool_history"


@pytest.mark.asyncio
async def test_parallel_tool_results_are_matched_by_id(
    dependencies: tuple[AsyncMock, AsyncMock, AsyncMock, CompletionService]
) -> None:
    llm, _, _, _ = dependencies
    llm.respond.return_value = response("ok")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
        result = await http.post("/v1/chat/completions", json={
            "model": settings.llm_model,
            "messages": [
                {"role": "user", "content": "look up"},
                {"role": "assistant", "tool_calls": [
                    {"id": "call_one", "type": "function", "function": {"name": "lookup", "arguments": '{"id": 1}'}},
                    {"id": "call_two", "type": "function", "function": {"name": "lookup", "arguments": '{"id": 2}'}},
                ]},
                {"role": "tool", "tool_call_id": "call_two", "content": "second"},
                {"role": "tool", "tool_call_id": "call_one", "content": "first"},
            ],
        })
    assert result.status_code == 200
    messages = llm.respond.await_args.args[0]
    assert [message.content for message in messages[-2:]] == ["first", "second"]
