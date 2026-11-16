from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):

    llm_host: str
    llm_model: str
    llm_timeout_seconds: float = Field(default=120, gt=0)

    mcp_url: str = "http://mcp:9000/mcp"
    mcp_timeout_seconds: float = Field(default=20, gt=0)

    qdrant_url: str

    log_level: str

    class Config:
        env_file = ".env"


settings = Settings()