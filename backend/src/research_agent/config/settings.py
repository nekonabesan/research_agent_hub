
import os

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):

    llm_host: str
    llm_model: str
    llm_timeout_seconds: float = Field(default=120, gt=0)

    mcp_url: str = "http://mcp:9000/mcp"
    mcp_timeout_seconds: float = Field(default=20, gt=0)
    redis_url: str = "redis://redis:6379/0"

    qdrant_url: str

    log_level: str

    max_internal_tool_calls: int = Field(
        default=3,
        ge=1,
        description="内部ツール呼び出しの最大回数。",
    )
    allowed_tools: list[str] = Field(
        default=[
            "list_files", 
            "read_file", 
            "websearch", 
            "searxng",
            "openalex_search",
            "openalex_hybrid_search",
            "get_pdf",
        ],
        description="許可されている内部ツールのリスト。",
    )
    openwebui_url: str = Field(
        default=os.getenv("OPENWEBUI_URL", "http://localhost:3000"),
        description="OpenWebUI backend URL",
    )
    openwebui_api_key: str = Field(
        default=os.getenv("OPENWEBUI_API_BEARER_TOKEN", ""),
        description="OpenWebUI API key",
    )

    class Config:
        env_file = ".env"


settings = Settings()