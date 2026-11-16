import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from research_agent.models.chat_request import ChatRequest
from research_agent.models.chat_response import ChatError, ChatResponse
from research_agent.services.chat_service import ChatService
from research_agent.services.errors import ChatFailure
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService

router = APIRouter()
chat_service = ChatService(LLMService(), MCPService())
logger = logging.getLogger(__name__)


@router.post(
    "/chat",
    response_model=ChatResponse,
    responses={502: {"model": ChatResponse}, 503: {"model": ChatResponse}, 504: {"model": ChatResponse}},
)
async def chat(request: ChatRequest) -> ChatResponse | JSONResponse:
    try:
        response = await chat_service.chat(request.message)
    except ChatFailure as error:
        # 障害を成功の回答として扱わず、内部例外を除いた構造化JSONを返す。
        logger.warning("Chat request failed (code=%s)", error.code)
        body = ChatResponse(
            status="error",
            response=error.message,
            error=ChatError(code=error.code, message=error.message, retryable=error.retryable),
        )
        return JSONResponse(status_code=error.http_status, content=body.model_dump())
    return ChatResponse(response=response)
