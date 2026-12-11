from pydantic import BaseModel, Field


class SemanticScholarError(Exception):
    """Semantic Scholar API 呼び出し失敗。"""
    pass


class SemanticScholarTimeoutError(SemanticScholarError):
    """Semantic Scholar API タイムアウト。"""
    pass


class SemanticScholarAuthor(BaseModel):
    author_id: str | None = Field(default=None, alias="authorId")
    name: str = ""


class SemanticScholarOpenAccessPdf(BaseModel):
    url: str | None = None
    status: str | None = None


class SemanticScholarTldr(BaseModel):
    model: str | None = None
    text: str | None = None


class SemanticScholarExternalIds(BaseModel):
    arxiv: str | None = Field(default=None, alias="ArXiv")
    doi: str | None = Field(default=None, alias="DOI")
    pubmed: str | None = Field(default=None, alias="PubMed")


class PaperMetadata(BaseModel):
    paper_id: str = Field(alias="paperId")
    title: str = "No Title"
    year: int | None = None
    authors: list[SemanticScholarAuthor] = Field(default_factory=list)
    citation_count: int = Field(default=0, alias="citationCount")
    influential_citation_count: int = Field(default=0, alias="influentialCitationCount")
    tldr: SemanticScholarTldr | None = None
    abstract: str | None = None
    url: str | None = None
    open_access_pdf: SemanticScholarOpenAccessPdf | None = Field(
        default=None, alias="openAccessPdf"
    )
    external_ids: SemanticScholarExternalIds | None = Field(
        default=None, alias="externalIds"
    )

    model_config = {"populate_by_name": True}
