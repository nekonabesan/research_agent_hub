import os

from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """環境変数から読み込むMCPサーバー設定。"""

    model_config = SettingsConfigDict(
        env_prefix="MCP_",
        env_ignore_empty=True,
    )

    host: str = Field(
        default="0.0.0.0",
        description="コンテナ内でMCPサーバーが待ち受けるアドレス。",
    )
    port: int = Field(
        default=9000,
        ge=1,
        le=65535,
        description="MCPサーバーの待ち受けポート。",
    )
    filesystem_root: Path = Field(
        default=Path("/workspace"),
        description="ファイル操作を許可する唯一のルートディレクトリ。",
    )
    filesystem_write_enabled: bool = Field(
        default=False,
        description="write_fileツールを公開するかどうか。既定では無効。",
    )
    websearch_provider: Literal["ddgs", "searxng"] = Field(
        default="ddgs",
        description="Web検索プロバイダ。ddgsまたは自己ホスト型searxng。",
    )
    websearch_timeout_seconds: int = Field(
        default=10,
        ge=1,
        le=60,
        description="Web検索プロバイダへの最大待ち時間（秒）。",
    )
    searxng_base_url: AnyHttpUrl | None = Field(
        default=None,
        description="SearXNGを選択した場合のベースURL。",
    )
    openalex_api_key: str | None = Field(
        default=os.getenv("OPEN_ALEX_API_KEY"),
        description="OpenAlex APIキー。",
    )
    max_internal_tool_calls: int = Field(
        default=3,
        ge=1,
        description="内部ツール呼び出しの最大回数。",
    )
    allowed_tools: list[str] = Field(
        default=["websearch", "searxng", "write_file"],
        description="許可されている内部ツールのリスト。",
    )