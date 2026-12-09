import os
import httpx
import logging

from collections.abc import Sequence

from research_agent_mcp.models.openalex import (
    OpenAlexSearchMode,
    OpenAlexError,
    OpenAlexTimeoutError,
    OpenAlexWork,
)

logger = logging.getLogger(__name__)


class OpenAlexMapper:
    @staticmethod
    def restore_abstract(
        abstract_index: dict[str, list[int]] | None,
    ) -> str | None:
        """
        abstract_inverted_indexから抽象テキストを復元する

        """
        # abstract_inverted_indexがNoneの場合はNoneを返す
        if not abstract_index:
            return None
        # abstract_inverted_indexが空でない場合、最大の位置を求める
        max_pos = max(
            pos
            for positions in abstract_index.values()
            for pos in positions
        )
        # tokensリストを作成し、各位置に対応するトークンを配置する
        tokens = [""] * (max_pos + 1)
        # abstract_inverted_indexの各トークンと位置をtokensリストに配置する
        for token, positions in abstract_index.items():
            for pos in positions:
                tokens[pos] = token
        # tokensリストを結合して抽象テキストを生成する
        return " ".join(tokens)

    @classmethod
    def to_work(cls, item: dict) -> OpenAlexWork:
        """
        OpenAlex APIのレスポンスからOpenAlexWorkを生成する
        Args:
            item (dict): OpenAlex APIのレスポンスの1件分のデータ

        Returns:
            OpenAlexWork: OpenAlexWorkオブジェクト
        """
        # OpenAlex APIのレスポンスから必要な情報を抽出する
        open_access = item.get("open_access") or {}
        best_oa_location = item.get("best_oa_location") or {}
        # best_oa_locationの内容をデバッグログに出力する
        logger.debug(
            "best_oa_location=%s",
            best_oa_location,
        )
        logger.warning(
            "OPENALEX_RAW_ID=%r",
            item.get("id"),
        )
        # best_oa_locationの内容を確認してOpenAlexWorkを構築する
        return OpenAlexWork(
            openalex_id=item.get("id", ""),
            title=item.get("title"),
            year=item.get("publication_year"),
            cited_by_count=item.get("cited_by_count"),
            doi=item.get("doi"),
            url=item.get("id"),
            abstract=cls.restore_abstract(
                item.get("abstract_inverted_index")
            ),
            relevance_score=item.get("relevance_score"),
            rerank_score=item.get("rerank_score"),
            pdf_url=best_oa_location.get("pdf_url"),
            oa_url=open_access.get("oa_url"),
            is_oa=open_access.get("is_oa"),
            has_fulltext=item.get("has_fulltext"),
        )


class OpenAlexSearchService:
    OPEN_ALEX_BASE_URL = os.getenv(
        "OPEN_ALEX_BASE_URL",
        "https://api.openalex.org",
    )

    def __init__(
        self,
        timeout_seconds: float = 10.0,
        api_key: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.api_key = api_key or os.getenv("OPEN_ALEX_API_KEY") or None
        self.transport = transport

    async def search(
        self,
        query: str,
        mode: OpenAlexSearchMode = OpenAlexSearchMode.KEYWORD,
        limit: int = 10,
        rerank: bool = False,
    ) -> Sequence[OpenAlexWork]:
        """
        OpenAlex APIで論文を検索する

        Args:
            query (str): 検索クエリ
            mode (OpenAlexSearchMode): 検索モード（キーワード検索 or セマンティック検索）
            limit (int): 取得する論文の最大件数
            rerank (bool): 再ランキングを行うかどうか

        Returns:
            Sequence[OpenAlexWork]: 検索結果の論文リスト
        """
        # OpenAlex APIに渡すパラメータを構築する
        params = {
            mode.value: query,
            "per_page": min(limit, 50),
        }
        # rerankが有効な場合、パラメータに追加する
        if rerank:
            params["rerank"] = "true"
        # APIキーが設定されている場合、パラメータに追加する
        if self.api_key:
            params["api_key"] = self.api_key
        # OpenAlex APIにリクエストを送信する
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                response = await client.get(
                    f"{self.OPEN_ALEX_BASE_URL}/works",
                    params=params,
                )
                # 【追加】429 レート制限時はLLMが状況を理解できるメッセージを返す
                if response.status_code == 429:
                    retry_after = response.headers.get("Retry-After")
                    detail = ""
                    try:
                        # エラーレスポンスのJSONから詳細メッセージを取得する
                        err_json = response.json()
                        # message、error、meta.noticeの順に詳細メッセージを取得する
                        detail = (
                            err_json.get("message")
                            or err_json.get("error")
                            or err_json.get("meta", {}).get("notice", "")
                        )
                    except ValueError:
                        detail = response.text[:200]
                    msg = "OpenAlex API rate limit exceeded (HTTP 429)."
                    if retry_after:
                        # Retry-Afterヘッダーがある場合は待機時間を案内する
                        msg += f" Retry after {retry_after} seconds."
                    if detail:
                        # エラー詳細がある場合はメッセージに追加する
                        msg += f" Details: {detail}"
                    else:
                        # エラー詳細がない場合は代替ソースの利用を案内する
                        msg += " Daily free budget exhausted or too many requests; do not retry immediately and use alternative sources (e.g., arXiv)."
                    raise OpenAlexError(msg)
                # ステータスコードが200でない場合は例外を発生させる
                response.raise_for_status()
                # レスポンスのJSONペイロードを取得する
                payload = response.json()
        except httpx.TimeoutException as error:
            raise OpenAlexTimeoutError from error
        except (httpx.HTTPError, ValueError) as error:
            raise OpenAlexError from error
        # レスポンスからresultsを取得する
        results = payload.get("results")
        # resultsがリストでない場合は例外を発生させる
        if not isinstance(results, list):
            raise OpenAlexError(
                "Invalid OpenAlex response",
            )
        # 検索結果をOpenAlexWorkのリストに変換する
        works: list[OpenAlexWork] = []
        # 各検索結果アイテムを処理する
        for item in results:
            if not isinstance(item, dict):
                continue
            # タイトルが存在しない場合はスキップする
            title = item.get("title")
            # タイトルが文字列でない場合はスキップする
            if not isinstance(title, str):
                continue
            # タイトルが有効な場合はOpenAlexWorkに変換してリストに追加する
            work = OpenAlexMapper.to_work(item)
            logger.warning(
                "OPENALEX_WORK_ID=%r",
                work.openalex_id,
            )
            works.append(
                #OpenAlexMapper.to_work(item)
                work
            )
        # 変換後のOpenAlexWorkのリストを返す
        return works


class OpenAlexSemanticSearchService:
    def __init__(
        self,
        search_service: OpenAlexSearchService,
    ):
        # OpenAlexSearchServiceを保持する
        self.search_service = search_service

    async def search(
        self,
        query: str,
        limit: int = 20,
    ) -> Sequence[OpenAlexWork]:
        # OpenAlexSearchServiceを使用してセマンティック検索を実行する
        return await self.search_service.search(
            query=query,
            mode=OpenAlexSearchMode.SEMANTIC,
            limit=limit,
        )


class OpenAlexHybridSearchService:
    def __init__(
        self,
        search_service: OpenAlexSearchService,
    ):
        self.search_service = search_service

    async def search(
        self,
        query: str,
        limit: int = 20,
    ) -> Sequence[OpenAlexWork]:
        """
        ハイブリッド検索を実行する
        Args:
            query (str): 検索クエリ
            limit (int, optional): 取得する論文の最大数。デフォルトは20。

        Returns:
            Sequence[OpenAlexWork]: 検索結果の論文リスト
        """
        # キーワード検索を実行する
        keyword_results = await self.search_service.search(
            query=query,
            mode=OpenAlexSearchMode.KEYWORD,
            limit=limit,
        )
        # セマンティック検索を実行する（無料枠上限の429やタイムアウト時はキーワード検索のみへフォールバック）
        try:
            semantic_results = await self.search_service.search(
                query=query,
                mode=OpenAlexSearchMode.SEMANTIC,
                limit=limit,
            )
        except OpenAlexError as error:
            logger.warning(
                "Semantic search failed (falling back to keyword search only): %s",
                error,
            )
            semantic_results = []

        # キーワード検索結果とセマンティック検索結果をマージする
        merged: dict[str, OpenAlexWork] = {}
        # 各論文を処理してマージする
        for paper in (
            list(keyword_results)
            + list(semantic_results)
        ):
            key = (
                paper.doi
                if paper.doi
                else paper.openalex_id
            )
            # 論文のキーを取得する（DOIが存在すればDOI、なければOpenAlex ID）
            current = merged.get(key)
            # 既にマージ済みの論文を取得する
            if current is None:
                merged[key] = paper
                continue
            # 既存の論文が存在しない場合は新しい論文を追加して次の論文へ
            current_score = current.relevance_score or 0.0
            new_score = paper.relevance_score or 0.0
            # 新しい論文のスコアが既存の論文のスコアより高い場合は置き換える
            if new_score > current_score:
                merged[key] = paper
        # マージ後の論文をスコア順にソートして返す
        return sorted(
            merged.values(),
            key=lambda paper: (
                paper.relevance_score or 0.0,
                paper.cited_by_count or 0,
            ),
            reverse=True,
        )


class OpenAlexService:
    OPEN_ALEX_BASE_URL = os.getenv(
        "OPEN_ALEX_BASE_URL",
        "https://api.openalex.org",
    )

    def __init__(
        self,
        timeout_seconds: float = 10.0,
        api_key: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        # 初期化処理
        self.timeout_seconds = timeout_seconds
        self.api_key = api_key
        self.transport = transport

    async def search(
        self,
        query: str,
        limit: int = 10,
    ) -> Sequence[OpenAlexWork]:
        """
        OpenAlex APIを使用して論文を検索する

        Args:
            query (str): 検索クエリ
            limit (int, optional): 取得する論文の最大数。デフォルトは10。

        Returns:
            Sequence[OpenAlexWork]: 検索結果の論文リスト
        """
        try:
            # OpenAlex APIに対して検索リクエストを送信する
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                # 検索リクエストを送信する
                response = await client.get(
                    f"{self.OPEN_ALEX_BASE_URL}/works",
                    params={
                        "search": query,
                        "per_page": limit,
                        **(
                            {"api_key": self.api_key}
                            if self.api_key
                            else {}
                        ),
                    },
                )
                # レスポンスのステータスコードを確認する
                response.raise_for_status()
                # レスポンスのJSONペイロードを取得する
                payload = response.json()
        except httpx.TimeoutException as error:
            raise OpenAlexTimeoutError from error
        except (httpx.HTTPError, ValueError) as error:
            raise OpenAlexError from error
        # レスポンスから検索結果を取得する
        results = payload.get("results")
        # 検索結果がリストでない場合はエラーを投げる
        if not isinstance(results, list):
            raise OpenAlexError(
                "Invalid OpenAlex response"
            )
        # 検索結果を格納するリストを初期化する
        works: list[OpenAlexWork] = []
        # 各検索結果を処理してOpenAlexWorkに変換する    
        for item in results:
            if not isinstance(item, dict):
                continue
            # タイトルが存在しない場合はスキップする
            title = item.get("title")
            # タイトルが文字列でない場合はスキップする
            if not isinstance(title, str):
                continue
            # DOIが存在すれば取得する
            works.append(
                OpenAlexMapper.to_work(item)
            )
        # 変換後の論文リストを返す
        return works