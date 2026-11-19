from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

class OpenAlexArguments(BaseModel):
    """OpenAlex検索ツールの入力パラメータ。"""
    model_config = ConfigDict(extra="forbid")
    query: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=256,
        ),
    ]
    max_results: Annotated[int, Field(ge=1, le=25)] = 10

class OpenAlexAuthor(BaseModel):
    """論文著者。"""
    model_config = ConfigDict(extra="allow")
    name: str


class OpenAlexWork(BaseModel):
    """OpenAlex論文情報。"""
    model_config = ConfigDict(extra="allow")
    title: str
    abstract: str | None = None
    publication_year: int | None = None
    doi: str | None = None
    cited_by_count: int | None = None
    authors: list[OpenAlexAuthor] = Field(
        default_factory=list,
    )
    url: str | None = None

class OpenAlexResponse(BaseModel):
    """OpenAlex検索結果。"""
    model_config = ConfigDict(extra="allow")
    query: str
    results: list[OpenAlexWork] = Field(
        default_factory=list,
    )