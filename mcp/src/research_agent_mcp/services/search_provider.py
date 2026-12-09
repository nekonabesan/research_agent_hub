import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from loguru import logger

import httpx
from ddgs import DDGS
from ddgs.exceptions import RatelimitException, TimeoutException


@dataclass(frozen=True)
class SearchResultItem:
    """検索プロバイダから受け取った未検証の結果。"""

    title: str
    url: str
    snippet: str


class SearchProviderError(Exception):
    """検索プロバイダの失敗を表す。外部メッセージは呼び出し元へ渡さない。"""


class SearchRateLimitError(SearchProviderError):
    """検索プロバイダがレート制限を返した場合のエラー。"""


class SearchTimeoutError(SearchProviderError):
    """検索プロバイダ側で通信がタイムアウトした場合のエラー。"""


class SearchProvider(Protocol):
    """検索エンジンを差し替えるための非同期インターフェース。"""

    async def search(
        self,
        query: str,
        max_results: int,
        region: str,
    ) -> Sequence[SearchResultItem]: ...


def _as_text(value: object) -> str:
    """外部JSONの値を安全に文字列へ変換する。"""
    return value if isinstance(value, str) else ""


class DuckDuckGoSearchProvider:
    """DDGSの同期APIをスレッドプール上で実行する検索プロバイダ。"""

    def __init__(self, timeout_seconds: int = 8) -> None:
        self.timeout_seconds = timeout_seconds

    async def search(
        self,
        query: str,
        max_results: int,
        region: str,
    ) -> Sequence[SearchResultItem]:
        # 同期通信をイベントループから分離する。DDGS側にも通信タイムアウトを
        # 設け、wait_forによるキャンセル後にワーカースレッドが長時間残らないようにする。
        return await asyncio.to_thread(
            self._search_sync,
            query,
            max_results,
            region,
        )

    def _search_sync(
        self,
        query: str,
        max_results: int,
        region: str,
    ) -> list[SearchResultItem]:
        try:
            with DDGS(timeout=self.timeout_seconds) as ddgs:
                raw_results = ddgs.text(
                    query,
                    region=region,
                    max_results=max_results,
                    backend="duckduckgo",
                )
        except RatelimitException as error:
            raise SearchRateLimitError from error
        except TimeoutException as error:
            raise SearchTimeoutError from error
        except Exception as error:
            raise SearchProviderError from error

        return [
            SearchResultItem(
                title=_as_text(result.get("title")),
                url=_as_text(result.get("href")),
                snippet=_as_text(result.get("body")),
            )
            for result in raw_results
        ]


class SearXNGSearchProvider:
    """自己ホスト型SearXNGのJSON検索APIを使うプロバイダ。"""

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        normalized_url = base_url.rstrip("/")
        self.search_url = (
            normalized_url
            if normalized_url.endswith("/search")
            else f"{normalized_url}/search"
        )
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    async def search(
        self,
        query: str,
        max_results: int,
        region: str,
    ) -> Sequence[SearchResultItem]:
        # SearXNGのlanguage指定は言語コードを使うため、DDGS形式のregionから
        # 言語部分（例: us-en の en）を渡す。
        language = region.rsplit("-", maxsplit=1)[-1]
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                transport=self.transport,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 "
                        "(X11; Linux x86_64) "
                        "AppleWebKit/537.36 "
                        "(KHTML, like Gecko) "
                        "Chrome/131.0 Safari/537.36"
                    ),
                    "Accept": "application/json",
                },
            ) as client:
                response = await client.get(
                    self.search_url,
                    params={
                        "q": query,
                        "format": "json",
                        "language": language,
                    },
                )
                logger.info(
                    "SearXNG request url={} query={} language={}",
                    self.search_url,
                    query,
                    language,
                )

                logger.info(
                    "SearXNG response status={}",
                    response.status_code,
                )

                logger.info(
                    "SearXNG content-type={}",
                    response.headers.get("content-type"),
                )

                logger.info(
                    "SearXNG response body={}",
                    response.text[:1000],
                )
                logger.info(
                    "headers={}",
                    dict(response.headers)
                )
            if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
                raise SearchRateLimitError
            response.raise_for_status()
            payload = response.json()
        except httpx.TimeoutException as error:
            raise SearchTimeoutError from error
        except httpx.HTTPStatusError as error:
            logger.error(
                "SearXNG HTTP status error status={} body={}",
                error.response.status_code,
                error.response.text[:1000],
            )
            raise SearchProviderError from error
        except httpx.HTTPError:
            logger.exception("SearXNG HTTP error")
            raise SearchProviderError
        except ValueError:
            logger.exception("SearXNG JSON parse error")
            raise SearchProviderError
        # 結果の形式を検証
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise SearchProviderError
        # 結果をSearchResultItemのリストに変換
        results: list[SearchResultItem] = []
        for result in payload["results"][:max_results]:
            if not isinstance(result, dict):
                continue
            url = _as_text(result.get("url"))
            if "/go/v1/" in url or len(url) > 200:
                url = ""

            results.append(
                SearchResultItem(
                    title=_as_text(result.get("title"))[:200],
                    url=url,
                    snippet=_as_text(result.get("content"))[:500],
                )
            )
        return results

