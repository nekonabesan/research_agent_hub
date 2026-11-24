from typing import Literal

from pydantic import BaseModel
from pydantic import Field

from research_agent_mcp.models.common import (
    ToolError,
    ToolResponse,
)

PdfErrorCode = Literal[
    "http_error",
    "timeout",
    "invalid_content_type",
    "download_failed",
]


class DownloadPdfData(BaseModel):
    """PDFダウンロード成功時の情報。"""
    status: Literal["success", "failed", "error"] = Field(
        description="処理結果。"
    )
    status_code: int | None = Field(
        description="HTTPステータスコード。"
    )
    url: str = Field(
        description="ダウンロード元URL。"
    )
    reason: str | None = Field(
        default=None,
        description="ダウンロード失敗の理由。"
    )
    filepath: str | None = Field(
        description="保存されたPDFファイルのパス。"
    )
    error: ToolError | None = Field(
        default=None,
        description="ダウンロード失敗時のエラー情報。"
    )


class DownloadPdfResponse(
    ToolResponse[DownloadPdfData]
):
    """PDFダウンロード結果。"""
    pass


class GetPdfResponse(BaseModel):
    status: Literal["success", "failed", "error"]
    document_id: str | None = None
    resource_path: str | None = None
    markdown: str | None = None
    abstract: str | None = None
    error: ToolError | None = None