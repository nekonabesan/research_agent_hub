from enum import Enum

from pydantic import BaseModel, Field, model_validator

from research_agent_mcp.services.utility.url_sanitizer import (
    UrlSanitizer,
)


class OpenAlexSearchMode(str, Enum):
    KEYWORD = "search"
    EXACT = "search.exact"
    SEMANTIC = "search.semantic"
    TITLE = "search.title"
    TITLE_ABSTRACT = "search.title_and_abstract"
    TITLE_ABSTRACT_KEYWORDS = "search.title_abstract_keywords"


class OpenAlexError(Exception):
    """
    OpenAlex API呼び出し失敗。
    """
    pass


class OpenAlexTimeoutError(OpenAlexError):
    """
    OpenAlex APIタイムアウト。
    """
    pass


class OpenAlexWork(BaseModel):
    openalex_id: str = ""

    title: str | None = None
    year: int | None = None
    cited_by_count: int | None = None

    doi: str | None = None
    url: str | None = None

    abstract: str | None = None

    relevance_score: float | None = None
    rerank_score: float | None = None

    pdf_url: str | None = None
    oa_url: str | None = None

    is_oa: bool | None = None
    has_fulltext: bool | None = None

    @model_validator(mode="after")
    def sanitize_urls(self) -> "OpenAlexWork":
        sanitizer = UrlSanitizer()

        self.doi = sanitizer.sanitize(self.doi) if self.doi else None
        self.url = sanitizer.sanitize(self.url) if self.url else None
        self.pdf_url = (
            sanitizer.sanitize(self.pdf_url)
            if self.pdf_url
            else None
        )
        self.oa_url = (
            sanitizer.sanitize(self.oa_url)
            if self.oa_url
            else None
        )

        return self


class OpenAlexSearchResult(BaseModel):
    query: str
    count: int
    papers: list[OpenAlexWork] = Field(default_factory=list)


class OpenAlexHybridSearchResult(BaseModel):
    query: str
    search_type: str = "hybrid"
    count: int
    papers: list[OpenAlexWork] = Field(default_factory=list)