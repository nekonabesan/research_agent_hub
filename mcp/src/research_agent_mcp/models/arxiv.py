import xml.etree.ElementTree as ET

from enum import StrEnum
from typing import Literal
from pydantic import BaseModel
from pydantic import Field


"""
### 2.3 検索フィールド

`search_query` 内では、`フィールド:検索語` の形式を使用できる。

| プレフィックス | 検索対象 |
|---|---|
| `ti` | タイトル |
| `au` | 著者 |
| `abs` | 要旨 |
| `co` | コメント |
| `jr` | 雑誌参照 |
| `cat` | 分野カテゴリ |
| `rn` | レポート番号 |
| `id` | ID。論文の取得には `id_list` を推奨 |
| `all` | 上記フィールドを横断 |

例えば `all:OpenVLA` はフィールド横断検索、`ti:OpenVLA` はタイトルの検索である。
"""
SearchCategory = Literal["ti", "au", "abs", "co", "jr", "cat", "rn", "all"]

class ArxivSearchCategory(StrEnum):
    TITLE = "ti"
    AUTHOR = "au"
    ABSTRACT = "abs"
    COMMENT = "co"
    JOURNAL = "jr"
    CATEGORY = "cat"
    REPORT_NUMBER = "rn"
    ALL = "all"

# ツールのインターフェース
class SearchQuery(BaseModel):
    query: str
    category: ArxivSearchCategory
    start_date: str | None = None
    end_date: str | None = None

# Arxiv API検索リクエストのクエリ
class SearchPapersRequestQuery(BaseModel):
    query: str
    start: int = 0
    max_results: int = 10


class ArxivError(Exception):
    pass


class ArxivTimeoutError(ArxivError):
    pass


class ArxivAuthor(BaseModel):
    name: str


class ArxivWork(BaseModel):
    arxiv_id: str
    title: str | None = None
    summary: str | None = None
    published: str | None = None
    updated: str | None = None
    doi: str | None = None
    journal_ref: str | None = None
    pdf_url: str | None = None
    abs_url: str | None = None
    primary_category: str | None = None
    authors: list[ArxivAuthor] = Field(
        default_factory=list,
    )
    categories: list[str] = Field(
        default_factory=list,
    )
    
    
    