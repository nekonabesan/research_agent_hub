from fastapi import FastAPI

from research_agent.api.chat import router as chat_router

app = FastAPI(
    title="Research Agent Hub",
    version="0.1.0",
)

app.include_router(chat_router)


@app.get("/")
async def root() -> dict:
    return {
        "service": "research-agent-hub",
        "status": "running",
    }


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
    }