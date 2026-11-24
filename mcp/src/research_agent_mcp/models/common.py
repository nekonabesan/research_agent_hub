from typing import Generic
from typing import Literal
from typing import TypeVar

from pydantic import BaseModel
from pydantic import Field


T = TypeVar("T")


class ToolError(BaseModel):
    """ツール共通の構造化エラー。"""

    code: str = Field(
        description="機械判定用エラーコード。"
    )

    message: str = Field(
        description="利用者およびLLM向けの説明。"
    )


class ToolResponse(BaseModel, Generic[T]):
    """全ツール共通レスポンス。"""

    status: Literal["success", "failed", "error"] = Field(
        description="処理結果。"
    )

    data: T | None = Field(
        default=None,
        description="成功時の戻り値。"
    )

    error: ToolError | None = Field(
        default=None,
        description="失敗時の構造化エラー。"
    )