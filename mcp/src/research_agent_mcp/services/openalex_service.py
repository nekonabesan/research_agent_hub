import os
import httpx

from enum import Enum
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class OpenAlexWork:
    openalex_id: str = ""
    title: str = ""
    year: int | None = None
    cited_by_count: int = 0
    doi: str | None = None
    url: str = ""
    abstract: str | None = None
    relevance_score: float | None = None
    rerank_score: float | None = None
    pdf_url: str | None = None
    oa_url: str | None = None
    is_oa: bool | None = None
    has_fulltext: bool | None = None

class OpenAlexMapper:
    @staticmethod
    def restore_abstract(
        abstract_index: dict[str, list[int]] | None,
    ) -> str | None:
        """
        abstract_inverted_indexから抽象テキストを復元する

        Args:
            abstract_index (dict[str, list[int]] | None): 抽象の逆インデックス

        Returns:
            str | None: 復元された抽象テキスト、またはNone
        """
        # abstract_inverted_indexがNoneの場合はNoneを返す
        if not abstract_index:
            return None
        # abstract_inverted_indexから最大の位置を取得する
        max_pos = max(
            pos
            for positions in abstract_index.values()
            for pos in positions
        )
        # 最大の位置に基づいてトークンリストを初期化する
        tokens = [""] * (max_pos + 1)
        # abstract_inverted_indexの各トークンを対応する位置に配置する
        for token, positions in abstract_index.items():
            for pos in positions:
                tokens[pos] = token
        # トークンリストを結合して文字列として返す
        return " ".join(tokens)

    @classmethod
    def to_work(cls, item: dict) -> OpenAlexWork:
        """
        OpenAlex APIのレスポンスからOpenAlexWorkオブジェクトを生成する

        Args:
            item (dict): OpenAlex APIのレスポンスアイテム

        Returns:
            OpenAlexWork: 生成されたOpenAlexWorkオブジェクト
        """
        open_access = item.get("open_access") or {}
        best_oa_location = item.get("best_oa_location") or {}
        return OpenAlexWork(
            openalex_id=item.get("id", ""),
            title=item.get("title", ""),
            year=item.get("publication_year"),
            cited_by_count=item.get("cited_by_count", 0),
            doi=item.get("doi"),
            url=item.get("id", ""),
            abstract=cls.restore_abstract(item.get("abstract_inverted_index")),
            relevance_score=item.get("relevance_score"),
            rerank_score=item.get("rerank_score"),
            pdf_url=best_oa_location.get("pdf_url"),
            oa_url=open_access.get("oa_url"),
            is_oa=item.get("open_access", {}).get("is_oa"),
            has_fulltext=item.get("has_fulltext"),
        )

class OpenAlexSearchMode(str, Enum):
    KEYWORD = "search"
    EXACT = "search.exact"
    SEMANTIC = "search.semantic"
    TITLE = "search.title"
    TITLE_ABSTRACT = ("search.title_and_abstract")
    TITLE_ABSTRACT_KEYWORDS = ("search.title_abstract_keywords")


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

class OpenAlexSearchService:

    OPEN_ALEX_BASE_URL = os.getenv("OPEN_ALEX_BASE_URL", "https://api.openalex.org")

    def __init__(
        self,
        timeout_seconds: float = 10.0,
        api_key: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.api_key = api_key
        self.transport = transport

    async def search(
        self,
        query: str,
        mode: OpenAlexSearchMode = OpenAlexSearchMode.KEYWORD,
        limit: int = 10,
        rerank: bool = False,
    ) -> Sequence[OpenAlexWork]:
        """
        OpenAlex APIを使用して論文を検索する

        Args:
            query (str): 検索クエリ
            mode (OpenAlexSearchMode): 検索モード
            limit (int): 取得する最大件数
            rerank (bool): Rerankを有効にするかどうか

        Returns:
            Sequence[OpenAlexWork]: 検索結果のOpenAlexWorkオブジェクトのリスト
        """
        # OpenAlex APIリクエスト用のクエリパラメータを準備する
        params = {
            mode.value: query,
            "per_page": min(limit, 50),
        }
        # Rerankパラメータを追加する場合
        if rerank:
            params["rerank"] = "true"
        # APIキーをクエリパラメータに追加する場合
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
            # ステータスコードがエラーの場合は例外を発生させる
            response.raise_for_status()
            # レスポンスのJSONペイロードを取得する
            payload = response.json()
        except httpx.TimeoutException as error:
            raise OpenAlexTimeoutError from error
        except (httpx.HTTPError, ValueError) as error:
            raise OpenAlexError from error
        # レスポンスから結果リストを取得する
        results = payload.get("results")
        # 結果リストが存在しない場合はエラーとする  
        if not isinstance(results, list):
            raise OpenAlexError(
                "Invalid OpenAlex response",
            )
        # 結果リストをOpenAlexWorkオブジェクトに変換する
        works: list[OpenAlexWork] = []
        # 各結果アイテムを順に処理する
        for item in results:
            if not isinstance(item, dict):
                continue
            # タイトルが存在しない場合はスキップする
            title = item.get("title")
            # タイトルが文字列でない場合はスキップする
            if not isinstance(title, str):
                continue
            # タイトルが有効な場合はOpenAlexWorkオブジェクトに変換して追加する
            works.append(OpenAlexMapper.to_work(item),)
        # 変換が完了した結果リストを返す
        return works


class OpenAlexSemanticSearchService:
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
        OpenAlexでセマンティック検索を実行する

        Args:
            query (str): 検索クエリ
            limit (int): 取得する最大件数

        Returns:
            Sequence[OpenAlexWork]: 検索結果のOpenAlexWorkオブジェクトのリスト
        """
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
        OpenAlexでハイブリッド検索を実行する

        Args:
            query (str): 検索クエリ
            limit (int): 取得する最大件数

        Returns:
            Sequence[OpenAlexWork]: 検索結果のOpenAlexWorkオブジェクトのリスト
        """
        # キーワード検索を実行する
        keyword_results = (
            await self.search_service.search(
                query=query,
                mode=OpenAlexSearchMode.KEYWORD,
                limit=limit,
            )
        )
        # セマンティック検索を実行する
        semantic_results = (
            await self.search_service.search(
                query=query,
                mode=OpenAlexSearchMode.SEMANTIC,
                limit=limit,
            )
        )
        # キーワード検索結果とセマンティック検索結果をマージする
        merged: dict[str, OpenAlexWork] = {}
        # 各論文を一意に識別するキーを用いてマージする
        for paper in (
            list(keyword_results)
            + list(semantic_results)
        ):
            # 論文の一意キーを取得する
            key = (
                paper.doi
                if paper.doi
                else paper.openalex_id
            )
            # 既にマージ済みの論文を取得する
            current = merged.get(key)
            # 既にマージ済みの論文が存在しない場合はそのまま追加する
            if current is None:
                merged[key] = paper
                continue
            # 既にマージ済みの論文が存在する場合はスコアを比較して更新するか判断する
            current_score = (current.relevance_score or 0.0)
            # 現在の論文のスコアを取得する
            new_score = (paper.relevance_score or 0.0)
            # 新しい論文のスコアを取得する
            if new_score > current_score:
                merged[key] = paper
        # マージが完了した結果をスコア順にソートして返す
        return sorted(
            merged.values(),
            key=lambda paper: (
                paper.relevance_score or 0.0,
                paper.cited_by_count,
            ),
            reverse=True,
        )


class OpenAlexService:
    """OpenAlex Works APIクライアント。"""

    OPEN_ALEX_BASE_URL = os.getenv("OPEN_ALEX_BASE_URL", "https://api.openalex.org")

    def __init__(
        self,
        timeout_seconds: float = 10.0,
        api_key: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.api_key = api_key
        self.transport = transport

    async def search(
        self,
        query: str,
        limit: int = 10,
    ) -> Sequence[OpenAlexWork]:
        """
        OpenAlex APIを検索し、論文情報のリストを返す。

        Args:
            query (str): 検索クエリ。
            limit (int): 取得する論文の最大件数。
        Returns:
            Sequence[OpenAlexWork]: 論文情報のリスト。
        Raises:
            OpenAlexTimeoutError: タイムアウトが発生した場合。
            OpenAlexError: その他のAPI呼び出し失敗。
        """
        try:
            # OpenAlex APIにリクエストを送信する。
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                response = await client.get(
                    f"{self.OPEN_ALEX_BASE_URL}/works",
                    params={
                        "search": query,
                        "per_page": limit,
                        **({"api_key": self.api_key} if self.api_key else {}),
                    },
                )
            # OpenAlex APIのレスポンスを取得する。
            response.raise_for_status()
            # OpenAlex APIのレスポンスをJSONとして解析する。
            payload = response.json()
        except httpx.TimeoutException as error:
            raise OpenAlexTimeoutError from error
        except (httpx.HTTPError, ValueError) as error:
            raise OpenAlexError from error
        results = payload.get("results")
        # OpenAlex APIのレスポンスから論文情報を抽出する。
        if not isinstance(results, list):
            raise OpenAlexError("Invalid OpenAlex response")
        # 論文情報を格納するリストを初期化する。
        works: list[OpenAlexWork] = []
        # 各結果アイテムを処理してOpenAlexWorkオブジェクトを作成する。
        for item in results:
            # 結果アイテムが辞書型でない場合はスキップする。
            if not isinstance(item, dict):
                continue
            # タイトルが存在しない場合はスキップする。
            title = item.get("title")
            # タイトルが文字列でない場合はスキップする。
            if not isinstance(title, str):
                continue
            # 論文情報をOpenAlexWorkオブジェクトとしてリストに追加する。
            works.append(
                OpenAlexWork(
                    title=title,
                    year=item.get("publication_year"),
                    cited_by_count=item.get("cited_by_count", 0),
                    doi=item.get("doi"),
                    url=item.get("id", ""),
                    abstract=None,
                )
            )
        # 
        return works