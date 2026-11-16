import re
from collections.abc import Sequence

from bs4 import BeautifulSoup
from pydantic import ValidationError

from research_agent_mcp.models.websearch import (
    MAX_RAW_TEXT_LENGTH,
    MAX_SEARCH_RESULTS,
    MAX_SNIPPET_LENGTH,
    MAX_TITLE_LENGTH,
    MAX_URL_LENGTH,
    WebSearchResult,
)
from research_agent_mcp.services.search_provider import SearchResultItem


def sanitize_text(text: str, max_length: int) -> str:
    """HTML由来の不要なタグを除き、LLMへ渡す文字列の長さを制限する。"""
    if not text:
        return ""

    # パース前にも入力長を制限し、異常に大きな検索結果による処理負荷を抑える。
    soup = BeautifulSoup(text[:MAX_RAW_TEXT_LENGTH], "html.parser")
    for element in soup(["script", "style"]):
        element.decompose()

    clean_text = re.sub(r"\s+", " ", soup.get_text(separator=" ")).strip()
    if len(clean_text) > max_length:
        return f"{clean_text[: max_length - 3]}..."
    return clean_text


def format_search_results(
    items: Sequence[SearchResultItem],
    max_results: int,
) -> list[WebSearchResult]:
    """未検証のプロバイダ結果を、件数・文字数・URLを検証したモデルへ変換する。"""
    formatted_results: list[WebSearchResult] = []

    for item in items[: min(max_results, MAX_SEARCH_RESULTS)]:
        title = sanitize_text(item.title, MAX_TITLE_LENGTH)
        snippet = sanitize_text(item.snippet, MAX_SNIPPET_LENGTH)
        url = item.url.strip()

        # 空のURLや極端に長いURLは、引用元として使えないため除外する。
        if not title or not url or len(url) > MAX_URL_LENGTH:
            continue

        try:
            # URLをHTTP(S)スキームへ検証し、出力モデルの型に変換する。
            formatted_results.append(
                WebSearchResult.model_validate(
                    {
                        "title": title,
                        "url": url,
                        "snippet": snippet,
                    }
                )
            )
        except ValidationError:
            # http/https以外のスキームなど、出典として不適切なURLは結果から除外する。
            continue

    return formatted_results
