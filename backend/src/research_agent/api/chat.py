import json
import logging
import time
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

from research_agent.config.settings import settings
from research_agent.agents.llm_factory import create_llm 
from research_agent.models.openai_chat import ChatCompletionRequest
from research_agent.services.completion_service import CompletionService
from research_agent.services.errors import ChatFailure
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService
from research_agent.services.tool_context import ToolContextStore
from research_agent.services.research_graph_service import ResearchGraphService
from research_agent.services.open_web_ui.chat_service import (
    ChatService as OpenWebUIChatService
)
from research_agent.services.open_web_ui.model_service import (
    ModelService as OpenWebUIModelService
)

logger = logging.getLogger(__name__)

router = APIRouter()
# OpenWebUI Connection
open_web_ui_model_service = OpenWebUIModelService()
open_web_ui_chat_service = OpenWebUIChatService()
# Completion Service
completion_service = CompletionService(
    LLMService(),
    MCPService(),
    ToolContextStore(),
)
research_graph_service = ResearchGraphService(
    llm=create_llm(),
    execution_mode=settings.graph_execution_mode or "series",
)

def openai_error(message: str, code: str, status: int, param: str | None = None) -> JSONResponse:
    error_type = "invalid_request_error" if status < 500 else "server_error"
    return JSONResponse(status_code=status, content={
        "error": {"message": message, "type": error_type, "param": param, "code": code}
    })

@router.get("/v1/models")
async def list_models() -> JSONResponse:
    """
    OpenWebUIのモデル一覧を返す。
    """
    return JSONResponse(await open_web_ui_model_service.list_models())

@router.get("/v1/chat")
async def chat() -> JSONResponse:
    """
    OpenWebUIのチャットエンドポイントを返す
    """
    return JSONResponse(await open_web_ui_chat_service.health())

#@router.post("/v1/chat/completions", response_model=None)
async def chat_completions(
    completion: ChatCompletionRequest,
    request: Request,
) -> StreamingResponse:
    """
    OpenWebUIのチャット補完をストリーミングで返す。

    Args:
        completion (ChatCompletionRequest): チャット補完リクエスト
        request (Request): FastAPIのリクエストオブジェクト
    Returns:
        StreamingResponse: チャット補完のストリーミングレスポンス
    """
    # モデルが設定されているか確認
    if completion.model != settings.llm_model:
        raise ChatFailure(
            code="model_not_found",
            message="The requested model is not available.",
            http_status=404,
        )
    # 初期メッセージと使用可能なツールを準備
    messages, tools = await completion_service.prepare(completion)
    # 使用可能なツールと初期メッセージをログに出力
    logger.warning("TOOLS=%s", tools)
    logger.warning("PREPARED MESSAGES=%s", messages)
    # スレッドIDを生成または取得
    thread_id = (
        request.headers.get("x-langgraph-thread-id")
        or f"chat-{uuid.uuid4().hex}"
    )
    # 補完IDと作成時刻を生成
    completion_id = f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())
    # 基本情報を設定
    base = {
        "id": completion_id,
        "created": created,
        "model": completion.model,
    }
    # チャット補完のストリーミングレスポンスを生成
    async def chunks() -> AsyncIterator[str]:
        # チャンクを生成する内部関数を定義
        def chunk(
            delta: dict[str, object],
            finish_reason: str | None = None,
        ) -> str:
            # チャンクのペイロードを作成
            payload = {
                **base,
                "object": "chat.completion.chunk",
                "choices": [
                    {
                        "index": 0,
                        "delta": delta,
                        "finish_reason": finish_reason,
                    }
                ],
            }
            # チャンクをJSON形式で返す
            return (
                f"data: "
                f"{json.dumps(payload, ensure_ascii=False)}"
                f"\n\n"
            )
        # 補完の実行を開始
        try:
            # 最初のチャンクとしてアシスタントの役割を送信
            yield chunk(
                {
                    "role": "assistant",
                    "content": "",
                }
            )
            # 補完を実行し、イベントを逐次処理
            async for event in completion_service.execute_graph(
                completion=completion,
                messages=messages,
                tools=tools,
                thread_id=thread_id,
            ):
                if event.kind == "content":
                    # コンテンツイベントのチャンクを生成
                    yield chunk({"content": event.content})
                elif event.kind == "tools":
                    # ツール呼び出しイベントのチャンクを生成
                    yield chunk(
                        {
                            "tool_calls": [
                                {
                                    "index": index,
                                    **call.model_dump(),
                                }
                                for index, call in enumerate(
                                    event.calls or []
                                )
                            ]
                        }
                    )
                elif event.kind == "finish":
                    # 補完終了イベントのチャンクを生成
                    yield chunk(
                        {},
                        finish_reason=event.content,
                    )
                    # 使用状況情報を含める場合のチャンクを生成
                    if (
                        completion.stream_options
                        and completion.stream_options.include_usage
                        and event.usage
                    ):
                        # 使用状況情報を含むチャンクのペイロードを生成
                        usage_payload = {
                            **base,
                            "object": "chat.completion.chunk",
                            "choices": [],
                            "usage": event.usage,
                        }
                        # 使用状況情報のチャンクを生成
                        yield (
                            f"data: "
                            f"{json.dumps(usage_payload, ensure_ascii=False)}"
                            f"\n\n"
                        )
        except ChatFailure as error:
            logger.warning(
                "Chat stream failed (code=%s)",
                error.code,
            )
            payload = {
                # エラー情報を含むチャンクを生成
                "error": {
                    "message": error.message,
                    "type": "server_error",
                    "code": error.code,
                }
            }
            # エラー情報のチャンクを生成
            yield (
                f"data: "
                f"{json.dumps(payload, ensure_ascii=False)}"
                f"\n\n"
            )
        finally:
            # ストリームの終了を示すチャンクを生成
            yield "data: [DONE]\n\n"
    # StreamingResponseを返す
    return StreamingResponse(
        chunks(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )


#@router.post("/v1/agents/research", response_model=None)
@router.post("/v1/chat/completions", response_model=None)
async def research_agents(
    completion: ChatCompletionRequest,
    request: Request,
) -> StreamingResponse:
    """
    LangGraphマルチエージェントによる自律リサーチ補完をストリーミングで返す。
    """
    #if completion.model != settings.llm_model:
    #    raise ChatFailure(
    #        code="model_not_found",
    #        message="The requested model is not available.",
    #        http_status=404,
    #        retryable=False,
    #    )

    if research_graph_service is None:
        raise ChatFailure(
            code="research_graph_unavailable",
            message="ResearchGraphService is not initialized.",
            http_status=503,
            retryable=False,
        )

    messages, tools = await completion_service.prepare(completion)
    thread_id = (
        request.headers.get("x-langgraph-thread-id")
        or f"research-{uuid.uuid4().hex}"
    )
    completion_id = f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())
    base = {
        "id": completion_id,
        "created": created,
        "model": completion.model,
    }

    async def chunks() -> AsyncIterator[str]:
        def chunk(
            delta: dict[str, object],
            finish_reason: str | None = None,
        ) -> str:
            payload = {
                **base,
                "object": "chat.completion.chunk",
                "choices": [
                    {
                        "index": 0,
                        "delta": delta,
                        "finish_reason": finish_reason,
                    }
                ],
            }
            return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

        try:
            yield chunk({"role": "assistant", "content": ""})

            async for event in research_graph_service.execute(
                completion=completion,
                messages=messages,
                tools=tools,
                thread_id=thread_id,
            ):
                if event.kind == "content":
                    yield chunk({"content": event.content})
                elif event.kind == "tools":
                    yield chunk(
                        {
                            "tool_calls": [
                                {
                                    "index": index,
                                    **call.model_dump(),
                                }
                                for index, call in enumerate(event.calls or [])
                            ]
                        }
                    )
                elif event.kind == "finish":
                    yield chunk({}, finish_reason=event.content)
                    if (
                        completion.stream_options
                        and completion.stream_options.include_usage
                        and event.usage
                    ):
                        usage_payload = {
                            **base,
                            "object": "chat.completion.chunk",
                            "choices": [],
                            "usage": event.usage,
                        }
                        yield f"data: {json.dumps(usage_payload, ensure_ascii=False)}\n\n"
        except ChatFailure as error:
            logger.warning("Research stream failed (code=%s)", error.code)
            payload = {
                "error": {
                "message": error.message,
                "type": "server_error",
                "code": error.code,
                }
            }
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        finally:
            yield "data: [DONE]\n\n"
    return StreamingResponse(
        chunks(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )




@router.get("/v1/chats")
async def get_list_chats() -> JSONResponse:
    """
    OpenWebUI Backendからチャットの一覧を取得
    
    Returns:
        チャットの一覧
    """
    return JSONResponse(await open_web_ui_chat_service.get_list_chats())

@router.get("/v1/chats/{chat_id}")
async def get_chats(chat_id: str) -> JSONResponse:
    """
    OpenWebUI Backendから指定されたチャットの履歴を取得
    
    Args:
        chat_id: 取得するチャットのID
    Returns:
        JSONResponse: 指定されたチャットの履歴を含むJSONレスポンス
    """
    return JSONResponse(await open_web_ui_chat_service.get_chats(chat_id))
