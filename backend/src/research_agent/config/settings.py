
import os

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):

    llm_host: str = Field(
        description="使用するLLMのホスト。",
    )
    llm_model: str = Field(
        description="使用するLLMモデル。",
    )
    llm_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("LLM_API_KEY", "API_KEY"),
    )
    llm_timeout_seconds: float = Field(
        default=1200, gt=0,
        description="LLMへのタイムアウト時間（秒）。",
    )
    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@db:5432/research_agent",
        description="アプリケーションとLangGraph Checkpointerで共有するPostgreSQL接続URL。",
    )
    langgraph_enabled: bool = Field(
        default=True,
        description="LangGraphによる補完オーケストレーションを有効にする。",
    )
    langgraph_checkpoint_schema: str = Field(
        default="public",
        description="LangGraphチェックポイントテーブルを配置するPostgreSQLスキーマ。",
    )
    mcp_url: str = Field(
        default=f"http://mcp:9000/mcp",
        description="MCPの接続URL。",
    )
    mcp_timeout_seconds: float = Field(
        default=1200, 
        gt=0,
        description="MCPへのタイムアウト時間（秒）。",
    )
    redis_url: str = Field(
        default=os.getenv("REDIS_URL", "redis://redis:6379/0"),
        description="Redisの接続URL。",
    )
    qdrant_url: str = Field(
        default=os.getenv("QDRANT_URL", "http://qdrant:6333"),
        description="Qdrantの接続URL。",
    )
    log_level: str = Field(
        default=os.getenv("LOG_LEVEL", "INFO"),
        description="ログレベル。",
    )
    langgraph_strict_msgpack: bool = Field(
        default=True,
        description="LangGraphチェックポイントの厳格なMessagePack復元を有効にする。",
    )
    max_internal_tool_calls: int = Field(
        default=3,
        ge=1,
        description="内部ツール呼び出しの最大回数。",
    )
    allowed_tools: list[str] = Field(
        default=[
            "read_container_file", 
            "websearch", 
            "searxng",
            "search_papers",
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
    workspace_root: str = Field(
        default=os.getenv("WORKSPACE_ROOT", "/workspace/"),
        description="コンテナ内ワークスペースのルートパス。",
    )
    graph_execution_mode: str = Field(
        default=os.getenv("GRAPH_EXECUTION_MODE", "series"),
        description="グラフベースの補完の実行モード。",
    )

    class Config:
        env_file = ".env"


settings = Settings()