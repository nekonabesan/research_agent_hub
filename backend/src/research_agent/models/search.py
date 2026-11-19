from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SearchResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    title: str
    url: str | None = None
    summary: str | None = None

    metadata: dict[str, Any] = Field(
        default_factory=dict,
    )


class SearchError(BaseModel):
    code: Literal[
        "invalid_request",
        "timeout",
        "rate_limited",
        "provider_error",
    ]
    message: str
    retryable: bool


class SearchResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: Literal[
        "success",
        "error",
    ]

    query: str

    results: list[SearchResult] = Field(
        default_factory=list,
    )

    error: SearchError | None = None

    source: str | None = None