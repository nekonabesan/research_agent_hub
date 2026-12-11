import asyncio
import json
import logging
import time
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlencode

from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from research_agent_mcp.config.settings import Settings
from research_agent_mcp.models.openalex import OpenAlexWork
from research_agent_mcp.models.semantic_scholar import (
    PaperMetadata,
    SemanticScholarError,
    SemanticScholarTimeoutError,
)
from research_agent_mcp.services.request.httpx_request_client import (
    HttpxRequestClient,
)
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)

logger = logging.getLogger(__name__)


class RateLimiter:
    def __init__(
        self, 
        min_interval: float = 1.05
    ) -> None:
        self.min_interval = min_interval
        self._last_call = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        """
        RateLimiter を使用してリクエスト間隔を制御する。
        """
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_call
            if elapsed < self.min_interval:
                wait_time = self.min_interval - elapsed
                logger.debug(
                    "Rate limiting Semantic Scholar request: sleeping %.2fs",
                    wait_time,
                )
                await asyncio.sleep(wait_time)
            self._last_call = time.monotonic()


class SemanticScholarService:
    _rate_limiter = RateLimiter(min_interval=1.05)
    DEFAULT_BASE_URL = "https://api.semanticscholar.org/graph/v1"
    DEFAULT_FIELDS = (
        "paperId,title,year,authors,citationCount,influentialCitationCount,"
        "tldr,abstract,url,openAccessPdf,externalIds"
    )

    def __init__(
        self,
        timeout_seconds: float = 30.0,
        request_client: RequestClient | None = None,
    ) -> None:
        """timeout_seconds は取得処理全体の制限時間。"""
        self.settings = Settings()
        self.timeout_seconds = timeout_seconds
        self.request_client = (
            request_client if request_client is not None else HttpxRequestClient()
        )
        base_url = getattr(
            self.settings, "semantic_scholar_base_url", self.DEFAULT_BASE_URL
        )
        self.search_endpoint = f"{str(base_url).rstrip('/')}/paper/search"
        self.api_key: str | None = getattr(
            self.settings, "semantic_scholar_api_key", None
        )

    def _build_year_filter(
        self, start_date: str | None, end_date: str | None
    ) -> str | None:
        """
        start_date / end_date (YYYY or YYYYMMDD or YYYY-MM-DD) から
        Semantic Scholar API 用の year パラメータ ("2023-2026", "2024-", "-2025") を構築する。
        """
        start_year = start_date[:4] if start_date and len(start_date) >= 4 else ""
        end_year = end_date[:4] if end_date and len(end_date) >= 4 else ""

        if start_year and end_year:
            return start_year if start_year == end_year else f"{start_year}-{end_year}"
        if start_year:
            return f"{start_year}-"
        if end_year:
            return f"-{end_year}"
        return None

    async def _fetch_with_rate_limit(
        self,
        url: str,
        max_retries: int = 3,
    ):
        """
        RateLimiter でリクエスト間隔を制御しつつ、HTTP 429 / 503 時はバックオフしてリトライする。
        """
        headers: dict[str, str] = {}
        if self.api_key:
            headers["x-api-key"] = self.api_key

        for attempt in range(max_retries + 1):
            await self._rate_limiter.wait()
            try:
                # RequestClient.download が headers 引数をサポートしている場合は渡す
                if headers:
                    try:
                        response = await self.request_client.download(url, headers=headers)  # type: ignore[call-arg]
                    except TypeError:
                        response = await self.request_client.download(url)
                else:
                    response = await self.request_client.download(url)
            except Exception:
                raise

            if 200 <= response.status_code < 300:
                return response

            if response.status_code in {429, 503} and attempt < max_retries:
                backoff = (2**attempt) * 2.0  # 2秒, 4秒, 8秒...
                logger.warning(
                    "Semantic Scholar returned HTTP %s. Retrying in %.1fs (attempt %d/%d)...",
                    response.status_code,
                    backoff,
                    attempt + 1,
                    max_retries,
                )
                await asyncio.sleep(backoff)
                continue

            raise SemanticScholarError(
                f"Semantic Scholar search failed: HTTP {response.status_code}"
            )

        raise SemanticScholarError(
            "Semantic Scholar search failed: Max retries exceeded"
        )

    @staticmethod
    def _to_openalex_work(paper: PaperMetadata) -> OpenAlexWork:
        """PaperMetadata を OpenAlexWork 互換モデルへ変換する。"""
        arxiv_id = paper.external_ids.arxiv if paper.external_ids else None
        doi = paper.external_ids.doi if paper.external_ids else None

        oa_url = paper.open_access_pdf.url if paper.open_access_pdf else None
        pdf_url = oa_url
        if not pdf_url and arxiv_id:
            pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"

        abstract_text = paper.abstract
        if not abstract_text and paper.tldr and paper.tldr.text:
            abstract_text = f"[TLDR] {paper.tldr.text}"

        doi_url = f"https://doi.org{doi}" if doi else None
        landing_url = paper.url or doi_url or (
            f"https://semanticscholar.org{paper.paper_id}"
        )

        is_oa = bool(pdf_url)

        return OpenAlexWork(
            openalex_id=f"s2:{paper.paper_id}",
            title=paper.title,
            year=paper.year,
            cited_by_count=paper.citation_count,
            doi=doi_url,
            url=landing_url,
            abstract=abstract_text,
            pdf_url=pdf_url,
            oa_url=oa_url or pdf_url,
            is_oa=is_oa,
            has_fulltext=is_oa,
        )

    async def search(
        self,
        query: str,
        category: str = "all",
        start_date: str | None = None,
        end_date: str | None = None,
        id_list: list[str] | None = None,
        start: int = 0,
        max_results: int = 10,
    ) -> Sequence[OpenAlexWork]:
        """
        Semantic Scholar API で論文を検索し、OpenAlexWork のシーケンスを返す。
        """
        params: dict[str, Any] = {
            "query": query,
            "offset": max(start, 0),
            "limit": min(max(max_results, 1), 100),
            "fields": self.DEFAULT_FIELDS,
        }

        year_filter = self._build_year_filter(start_date, end_date)
        if year_filter:
            params["year"] = year_filter

        try:
            logger.warning("SEMANTIC_SCHOLAR_SEARCH_QUERY=%r", query)
            url = f"{self.search_endpoint}?{urlencode(params)}"

            async with asyncio.timeout(self.timeout_seconds):
                response = await self._fetch_with_rate_limit(url)

            payload = json.loads(response.content)
            raw_items = payload.get("data", [])

            works: list[OpenAlexWork] = []
            for item in raw_items:
                paper = PaperMetadata.model_validate(item)
                logger.warning("SEMANTIC_SCHOLAR_PAPER_ID=%r", paper.paper_id)
                works.append(self._to_openalex_work(paper))

            return works

        except (TimeoutError, PlaywrightTimeoutError) as e:
            logger.exception("Semantic Scholar search timed out")
            raise SemanticScholarTimeoutError(
                "Semantic Scholar search timed out"
            ) from e
        except RequestClientError as e:
            cause: BaseException = e
            while cause.__cause__ is not None:
                cause = cause.__cause__
            if isinstance(cause, (TimeoutError, PlaywrightTimeoutError)):
                logger.exception("Semantic Scholar search timed out")
                raise SemanticScholarTimeoutError(
                    "Semantic Scholar search timed out"
                ) from e
            logger.exception("Semantic Scholar search failed")
            raise SemanticScholarError("Semantic Scholar search failed") from e
        except SemanticScholarError:
            logger.exception("Semantic Scholar search failed")
            raise
        except Exception as e:
            logger.exception("Semantic Scholar search failed")
            raise SemanticScholarError("Semantic Scholar search failed") from e
