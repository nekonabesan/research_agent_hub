import asyncio
import re

from loguru import logger

from research_agent_mcp.models.websearch import (
    MAX_QUERY_LENGTH,
    MAX_SEARCH_RESULTS,
    WebSearchError,
    WebSearchErrorCode,
    WebSearchResponse,
)
from research_agent_mcp.services.search_provider import (
    SearchProvider,
    SearchProviderError,
    SearchRateLimitError,
    SearchTimeoutError,
)
from research_agent_mcp.utility.search_utils import format_search_results

REGION_PATTERN = re.compile(r"^[a-z]{2}-[a-z]{2}$")


class WebSearchService:
    """検索・検証・安全な構造化エラー応答をまとめて扱うサービス。"""

    def __init__(self, provider: SearchProvider, timeout_seconds: float = 10.0) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.provider = provider
        self.timeout_seconds = timeout_seconds

    async def search(
        self,
        query: str,
        max_results: int = 3,
        region: str = "us-en",
    ) -> WebSearchResponse:
        """入力を検証し、成功・失敗のどちらも同一スキーマで返す。"""
        normalized_query = query.strip() if isinstance(query, str) else ""
        response_query = normalized_query[:MAX_QUERY_LENGTH]

        if not normalized_query or len(normalized_query) > MAX_QUERY_LENGTH:
            return self._error_response(
                response_query,
                code="invalid_request",
                message=f"検索クエリは1〜{MAX_QUERY_LENGTH}文字で指定してください。",
                retryable=False,
            )
        if not 1 <= max_results <= MAX_SEARCH_RESULTS:
            return self._error_response(
                response_query,
                code="invalid_request",
                message=f"max_resultsは1〜{MAX_SEARCH_RESULTS}の範囲で指定してください。",
                retryable=False,
            )

        normalized_region = region.strip().lower() if isinstance(region, str) else ""
        if not REGION_PATTERN.fullmatch(normalized_region):
            return self._error_response(
                response_query,
                code="invalid_request",
                message="regionはus-enのような国コード-言語コード形式で指定してください。",
                retryable=False,
            )

        try:
            raw_results = await asyncio.wait_for(
                self.provider.search(
                    normalized_query,
                    max_results=max_results,
                    region=normalized_region,
                ),
                timeout=self.timeout_seconds,
            )
            formatted_results = format_search_results(raw_results, max_results)
        except (TimeoutError, SearchTimeoutError):
            logger.warning("Web search timed out")
            return self._error_response(
                response_query,
                code="timeout",
                message="Web検索がタイムアウトしました。時間をおいて再試行してください。",
                retryable=True,
            )
        except SearchRateLimitError:
            logger.warning("Web search provider rate limit reached")
            return self._error_response(
                response_query,
                code="rate_limited",
                message="検索サービスの利用制限に達しました。時間をおいて再試行してください。",
                retryable=True,
            )
        except SearchProviderError as error:
            # 例外メッセージにはURLやクエリが含まれることがあるため、型だけ記録する。
            logger.warning("Web search provider failed (type={})", type(error).__name__)
            return self._provider_error_response(response_query)
        except Exception as error:
            # 予期しない障害もサーバーを停止させず、内部情報を隠した応答にする。
            logger.error("Unexpected web search failure (type={})", type(error).__name__)
            return self._provider_error_response(response_query)

        return WebSearchResponse(
            status="success",
            query=normalized_query,
            results=formatted_results,
            error=None,
        )

    @staticmethod
    def _error_response(
        query: str,
        *,
        code: WebSearchErrorCode,
        message: str,
        retryable: bool,
    ) -> WebSearchResponse:
        return WebSearchResponse(
            status="error",
            query=query,
            results=[],
            error=WebSearchError(
                code=code,
                message=message,
                retryable=retryable,
            ),
        )

    @classmethod
    def _provider_error_response(cls, query: str) -> WebSearchResponse:
        return cls._error_response(
            query,
            code="provider_error",
            message="検索サービスに接続できませんでした。設定またはネットワークを確認してください。",
            retryable=True,
        )
