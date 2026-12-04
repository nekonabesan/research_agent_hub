from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager

from research_agent.api.chat import openai_error
from research_agent.api.chat import router as chat_router
from research_agent.agents.checkpointer import postgres_checkpointer
from research_agent.config.settings import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    LangGraph Checkpointerの接続をアプリケーションのライフサイクルに結び付ける。
    
    Args:
        app (FastAPI): アプリケーションインスタンス。
    Yields:
        None: アプリケーションの起動と終了を制御する。
    """
    if settings.langgraph_enabled:
        async with postgres_checkpointer() as checkpointer:
            app.state.langgraph_checkpointer = checkpointer
            # 起動時に生成したSaverを既存のCompletionServiceへ接続し、全リクエストで再利用する。
            from research_agent.api.chat import completion_service
            completion_service.set_checkpointer(checkpointer)
            yield
    else:
        app.state.langgraph_checkpointer = None
        yield

app = FastAPI(
    title="Research Agent Hub",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    issue = error.errors()[0]
    location = issue["loc"]
    if location and location[0] == "body":
        location = location[1:]
    param = ".".join(str(part) for part in location) or None
    return openai_error(issue["msg"], "invalid_request", 400, param)


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "service": "research-agent-hub",
        "status": "running",
    }


@app.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "ok",
    }