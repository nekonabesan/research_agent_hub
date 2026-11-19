import json
import logging
import time
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse

from research_agent.config.settings import settings
from research_agent.models.openai_chat import ChatCompletionRequest
from research_agent.services.completion_service import CompletionEvent, CompletionService
from research_agent.services.errors import ChatFailure
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService
from research_agent.services.tool_context import ToolContextStore

router = APIRouter()
completion_service = CompletionService(LLMService(), MCPService(), ToolContextStore())
logger = logging.getLogger(__name__)


def openai_error(message: str, code: str, status: int, param: str | None = None) -> JSONResponse:
    error_type = "invalid_request_error" if status < 500 else "server_error"
    return JSONResponse(status_code=status, content={
        "error": {"message": message, "type": error_type, "param": param, "code": code}
    })


@router.get("/v1/models")
async def list_models() -> dict[str, object]:
    return {
        "object": "list",
        "data": [{"id": settings.llm_model, "object": "model", "created": 0, "owned_by": "ollama"}],
    }


@router.post("/v1/chat/completions", response_model=None)
async def chat(completion: ChatCompletionRequest) -> JSONResponse | StreamingResponse:
    if completion.model != settings.llm_model:
        return openai_error("The requested model is not available.", "model_not_found", 404, "model")
    try:
        # 完了サービス向けのメッセージやツールを準備する
        messages, tools = await completion_service.prepare(completion)
        logger.warning("TOOLS=%s", tools)
        logger.warning("PREPARED MESSAGES=%s", messages)
        events = completion_service.complete(completion, messages, tools)
        first = await anext(events)
    except ChatFailure as error:
        logger.warning("Chat request failed (code=%s)", error.code)
        return openai_error(error.message, error.code, error.http_status)

    completion_id = f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())
    base = {"id": completion_id, "created": created, "model": completion.model}

    async def all_events() -> AsyncIterator[CompletionEvent]:
        try:
            yield first
            async for event in events:
                yield event
        finally:
            await events.aclose()

    if completion.stream:
        async def chunks() -> AsyncIterator[str]:
            def chunk(delta: dict[str, object], finish_reason: str | None = None) -> str:
                payload = {
                    **base, "object": "chat.completion.chunk",
                    "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
                }
                return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

            try:
                yield chunk({"role": "assistant", "content": ""})
                async for event in all_events():
                    if event.kind == "content":
                        yield chunk({"content": event.content})
                    elif event.kind == "tools":
                        yield chunk({"tool_calls": [
                            {"index": index, **call.model_dump()} for index, call in enumerate(event.calls or [])
                        ]})
                    else:
                        yield chunk({}, event.content)
                        if completion.stream_options and completion.stream_options.include_usage:
                            usage = {**base, "object": "chat.completion.chunk", "choices": [], "usage": event.usage}
                            yield f"data: {json.dumps(usage, ensure_ascii=False)}\n\n"
            except ChatFailure as error:
                logger.warning("Chat stream failed (code=%s)", error.code)
                payload = {"error": {"message": error.message, "type": "server_error", "code": error.code}}
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                return
            finally:
                await events.aclose()
            yield "data: [DONE]\n\n"

        return StreamingResponse(chunks(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    content = ""
    calls = []
    finish_reason = "stop"
    usage = None
    try:
        async for event in all_events():
            if event.kind == "content":
                content += event.content
            elif event.kind == "tools":
                calls = [call.model_dump() for call in event.calls or []]
            else:
                finish_reason = event.content
                usage = event.usage
    except ChatFailure as error:
        logger.warning("Chat request failed (code=%s)", error.code)
        return openai_error(error.message, error.code, error.http_status)
    message: dict[str, object] = {"role": "assistant", "content": content or None}
    if calls:
        message["tool_calls"] = calls
    return JSONResponse(content={
        **base, "object": "chat.completion",
        "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
        "usage": usage,
    })
