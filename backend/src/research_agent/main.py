from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from research_agent.api.chat import openai_error
from research_agent.api.chat import router as chat_router

app = FastAPI(
    title="Research Agent Hub",
    version="0.1.0",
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