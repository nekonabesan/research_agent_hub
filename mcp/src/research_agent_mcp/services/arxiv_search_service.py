import asyncio
import logging
import time
from collections.abc import Sequence
from urllib.parse import urlencode

import feedparser
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from research_agent_mcp.config.settings import Settings
from research_agent_mcp.models.arxiv import (
    ArxivError,
    ArxivTimeoutError,
    ArxivWork,
)
from research_agent_mcp.models.openalex import (
    OpenAlexWork,
)
from research_agent_mcp.models.arxiv import (
    ArxivSearchCategory,
    SearchQuery,
    SearchPapersRequestQuery,
)
from research_agent_mcp.services.arxiv.arxiv_mapper import (
    ArxivMapper,
)
from research_agent_mcp.services.request.httpx_request_client import (
    HttpxRequestClient
)
from research_agent_mcp.services.request.camoufox.download_service import (
    CamoufoxDownloadService,
)
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)

logger = logging.getLogger(__name__)


class ArxivSearchService:
    _rate_lock = asyncio.Lock()
    _last_request_time: float = 0.0
    MIN_INTERVAL_SECONDS: float = 3.1  # 公式推奨の3秒に少し余裕を持たせる

    def __init__(
        self,
        timeout_seconds: float = 30.0,
        request_client: RequestClient | None = None,
    ) -> None:
        """timeout_seconds はブラウザ起動を含む取得処理全体の制限時間。"""
        self.settings = Settings()
        self.timeout_seconds = timeout_seconds
        self.request_client = (
            request_client if request_client is not None else HttpxRequestClient()
        )
        self.arxiv_base_url = (
            f"{str(self.settings.arxiv_base_url).rstrip('/')}"
            "/api/query"
        )

    def build_search_query(
        self, 
        search_query: SearchQuery
    ) -> str:
        """
        arXiv API 用の検索クエリを構築する。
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
        """
        try:
            category = search_query.category
            # arXiv API でサポートされている検索カテゴリのみを許可
            if category not in ArxivSearchCategory:
                # id は検索カテゴリとしてサポートされていないため、id_list を使用する
                raise ValueError(f"Invalid arXiv search category: {category}")
            query = f"{category}:{search_query.query}"
            # 開始日と終了日の両方が指定されている場合のみ、投稿日の範囲を追加
            # https://export.arxiv.org/api/query?search_query=au:del_maestro+AND+submittedDate:[202301010600+TO+202401010600]
            if search_query.start_date is not None and search_query.end_date is not None:
                # 開始日は00:00、終了日は23:59までを含める
                query = f"{query} AND submittedDate:[{search_query.start_date}0000+TO+{search_query.end_date}2359]"
            return query
        except ValueError:
            logger.exception("Invalid arXiv search category")
            raise
        except Exception as e:
            logger.exception("Failed to build arXiv search query")
            raise ArxivError("Failed to build arXiv search query") from e

    
    async def _fetch_with_rate_limit(
        self,
        url: str,
        max_retries: int = 3,
    ):
        """
        3秒以上の間隔を空けつつ、HTTP 429 時はバックオフしてリトライする
        
        Args:
            url: リクエスト先の URL
            max_retries: 最大リトライ回数

        Returns:
            成功時の HTTP レスポンス
        """
        # 初回リクエストを含め、最大 max_retries + 1 回試行する
        for attempt in range(max_retries + 1):
            async with self._rate_lock:
                # 前回のリクエストからの経過時間を確認する
                elapsed = time.monotonic() - ArxivSearchService._last_request_time
                # 最小間隔に満たない場合は、残り時間だけ待機する
                if elapsed < self.MIN_INTERVAL_SECONDS:
                    wait_time = self.MIN_INTERVAL_SECONDS - elapsed
                    logger.debug("Rate limiting arXiv request: sleeping %.2fs", wait_time)
                    await asyncio.sleep(wait_time)
                # HTTP リクエストを送信する
                try:
                    # HTTP リクエストを送信する
                    response = await self.request_client.download(url)
                finally:
                    # 通信完了時刻を記録
                    ArxivSearchService._last_request_time = time.monotonic()
            # 成功時
            if 200 <= response.status_code < 300:
                return response
            # 429 (Too Many Requests) または 503 (一時的な過負荷) の場合は待機してリトライ
            if response.status_code in {429, 503} and attempt < max_retries:
                backoff = (2 ** attempt) * 5.0  # 5秒, 10秒, 20秒...
                logger.warning(
                    "arXiv returned HTTP %s. Retrying in %.1fs (attempt %d/%d)...",
                    response.status_code,
                    backoff,
                    attempt + 1,
                    max_retries,
                )
                # バックオフ時間だけ待機してから再試行する
                await asyncio.sleep(backoff)
                continue
            # それ以外のエラー、またはリトライ上限超過
            raise ArxivError(f"arXiv search failed: HTTP {response.status_code}")
        # リトライ上限に達した場合はエラーを送出する
        raise ArxivError("arXiv search failed: Max retries exceeded")
    
    
    async def search(
        self,
        query: str,
        category: str,
        start_date: str | None = None,
        end_date: str | None = None,
        id_list: list[str] | None = None,
        start: int = 0,
        max_results: int = 10,
    ) -> Sequence[OpenAlexWork]:
        # arXiv API に渡す検索パラメータを組み立てる
        params = {
            "search_query": self.build_search_query(
                SearchQuery(
                    query=query,
                    category=category,
                    start_date=start_date,
                    end_date=end_date,
                )
            ),
            "id_list": ",".join(id_list) if id_list else "",
            "start": start,
            "max_results": max_results,
        }
        try:
            # 検索クエリをログに出力
            logger.warning("ARXIV_SEARCH_QUERY=%r \n\n", query)
            # 検索パラメータを URL に付加
            url = f"{self.arxiv_base_url}?{urlencode(params)}"
            # レート制限・リトライ付きでリクエストを実行
            async with asyncio.timeout(self.timeout_seconds):
                response = await self._fetch_with_rate_limit(url)
            # レスポンスをフィードとして解析
            feed = feedparser.parse(response.content)
            works: list[OpenAlexWork] = []
            # 各エントリから論文情報を抽出して OpenAlexWork に変換
            for entry in feed.entries:
                arxiv_id = entry.id.split("/abs/")[-1] if hasattr(entry, "id") else ""
                pdf_url = None
                # PDF リンクを探す
                for link in getattr(entry, "links", []):
                    if getattr(link, "title", None) == "pdf":
                        pdf_url = link.href
                        break
                # 論文情報を ArxivWork にまとめる
                paper = ArxivWork(
                    arxiv_id=arxiv_id,
                    title=getattr(entry, "title", None),
                    summary=getattr(entry, "summary", None),
                    published=getattr(entry, "published", None),
                    updated=getattr(entry, "updated", None),
                    doi=getattr(entry, "arxiv_doi", None),
                    journal_ref=getattr(entry, "arxiv_journal_ref", None),
                    primary_category=(
                        entry.tags[0]["term"]
                        if getattr(entry, "tags", None)
                        else None
                    ),
                    pdf_url=pdf_url,
                    abs_url=getattr(entry, "id", None),
                )
                logger.warning("ARXIV_WORK_ID=%r", paper.arxiv_id)
                # ArxivWork を OpenAlexWork に変換して結果に追加
                works.append(ArxivMapper.to_openalex_work(paper))
            # 変換した論文一覧を返す
            return works
        except (TimeoutError, PlaywrightTimeoutError) as e:
            logger.exception("arXiv search timed out")
            raise ArxivTimeoutError("arXiv search timed out") from e
        except RequestClientError as e:
            cause: BaseException = e
            while cause.__cause__ is not None:
                cause = cause.__cause__
            if isinstance(cause, (TimeoutError, PlaywrightTimeoutError)):
                logger.exception("arXiv search timed out")
                raise ArxivTimeoutError("arXiv search timed out") from e
            logger.exception("arXiv search failed")
            raise ArxivError("arXiv search failed") from e
        except ArxivError:
            logger.exception("arXiv search failed")
            raise
        except Exception as e:
            logger.exception("arXiv search failed")
            raise ArxivError("arXiv search failed") from e