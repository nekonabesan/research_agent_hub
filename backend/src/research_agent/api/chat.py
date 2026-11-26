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
from research_agent.services.open_web_ui_service import OpenWebUIService
from research_agent.services.open_web_ui.chat_history_service import (
    ChatHistoryService as OpenWebUIChatHistoryService
)
from research_agent.services.open_web_ui.chat_service import (
    ChatService as OpenWebUIChatService
)
from research_agent.services.open_web_ui.model_service import (
    ModelService as OpenWebUIModelService
)

logger = logging.getLogger(__name__)

router = APIRouter()
# OpenWebUI Connection
open_web_ui_service = OpenWebUIService()
open_web_ui_model_service = OpenWebUIModelService(open_web_ui_service)
open_web_ui_chat_service = OpenWebUIChatService(open_web_ui_service)
open_web_ui_chat_history_service = OpenWebUIChatHistoryService(open_web_ui_service)
# Completion Service
completion_service = CompletionService(LLMService(), MCPService(), ToolContextStore())

def openai_error(message: str, code: str, status: int, param: str | None = None) -> JSONResponse:
    error_type = "invalid_request_error" if status < 500 else "server_error"
    return JSONResponse(status_code=status, content={
        "error": {"message": message, "type": error_type, "param": param, "code": code}
    })

@router.get("/v1/models")
async def list_models():
    """
    OpenWebUIのモデル一覧を返す。
    """
    return await open_web_ui_model_service.list_models()

@router.get("/v1/chat")
async def chat() -> dict[str, str]:
    """
    OpenWebUIのチャットエンドポイントを返す
    """
    return await open_web_ui_chat_service.health()

@router.post("/v1/chat/completions", response_model=None)
async def chat_completions(completion: ChatCompletionRequest) -> JSONResponse | StreamingResponse:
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

@router.get("/v1/chats/{chat_id}")
async def get_chats(chat_id: str):
    """
    OpenWebUI Backendから指定されたチャットの履歴を取得
    
    Args:
        chat_id: 取得するチャットのID
    Returns:
        指定されたチャットの履歴
    """
    return await open_web_ui_chat_history_service.get_chat(chat_id)
