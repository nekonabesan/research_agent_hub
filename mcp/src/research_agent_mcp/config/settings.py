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
    llm_timeout_seconds: float = Field(
        default=1200, gt=0,
        description="LLMへのタイムアウト時間（秒）。",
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
    arxiv_base_url: AnyHttpUrl = Field(
        default=os.getenv("ARXIV_BASE_URL", "https://export.arxiv.org"),
        description="arXiv APIのベースURL。",
    )
    max_internal_tool_calls: int = Field(
        default=3,
        ge=1,
        description="内部ツール呼び出しの最大回数。",
    )
    allowed_tools: list[str] = Field(
        default=[
            "websearch", 
            "searxng",
            "read_container_file",
            "search_papers",
            "get_pdf",
        ],
        description="許可されている内部ツールのリスト。",
    )
    work_directory: Path = Field(
        default=Path("./workspace"),
        description="作業ディレクトリ。",
    )
    pdf_download_path: Path = Field(
        default=Path("./workspace/papers"),
        description="ダウンロードしたPDFファイルの保存先ディレクトリ。",
    )
    docling_url: str = Field(
        description="Docling Serve APIのベースURL。",
        default="http://docling:5001",
    )
    workspace_root: str = Field(
        default=os.getenv("WORKSPACE_ROOT", "/workspace/"),
        description="コンテナ内ワークスペースのルートパス。",
    )
    