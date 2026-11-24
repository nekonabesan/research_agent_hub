from typing import Literal
from typing import Any

from pydantic import BaseModel
from pydantic import Field

from research_agent_mcp.models.common import (
    ToolError,
    ToolResponse,
)

class DocumentPackageData(BaseModel):
    document_id: str | None = Field(
        description="文書ID"
    )
    status: Literal["success", "failed", "cached", "error"] = Field(
        description="処理結果。"
    )
    output_dir: str = Field(
        description="成果物ディレクトリ"
    )
    datapackage: dict[str, Any] | None = Field(
        default=None,
        description=""
    )
    cache_hit: bool = Field(
        description="キャッシュ利用有無"
    )
    reason: str | None = Field(
        default=None,
        description="文書変換失敗の理由。"
    )
    filepath: str | None = Field(
        description="成果物ディレクトリのパス。"
    )
    error: ToolError | None = Field(
        default=None,
        description="文書変換失敗時のエラー情報。"
    )


class DocumentPackageResponse(
    ToolResponse[DocumentPackageData]
):
    pass