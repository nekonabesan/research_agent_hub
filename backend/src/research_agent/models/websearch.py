from typing import Annotated, Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, StringConstraints, UrlConstraints, model_validator


class WebSearchArguments(BaseModel):
    """LLMが生成した引数を、MCPへ送信する前に検証する。"""

    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]
    max_results: Annotated[int, Field(strict=True, ge=1, le=5)] = 3
    region: Annotated[str, StringConstraints(pattern=r"^[a-z]{2}-[a-z]{2}$")] = "us-en"


class SearchResult(BaseModel):
    title: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    url: Annotated[AnyHttpUrl, UrlConstraints(max_length=2048)]
    snippet: Annotated[str, StringConstraints(max_length=400)]


class SearchError(BaseModel):
    code: Literal["invalid_request", "timeout", "rate_limited", "provider_error"]
    message: str
    retryable: bool


class SearchResponse(BaseModel):
    """外部から受信した構造化結果の形と成功・失敗の整合性を検証する。"""

    status: Literal["success", "error"]
    query: Annotated[str, StringConstraints(max_length=256)]
    results: Annotated[list[SearchResult], Field(max_length=5)]
    error: SearchError | None

    @model_validator(mode="after")
    def validate_status(self) -> "SearchResponse":
        if self.status == "success" and self.error is not None:
            raise ValueError("successful search must not contain an error")
        if self.status == "error" and (self.error is None or self.results):
            raise ValueError("failed search must contain an error and no results")
        return self
