import os
import httpx

from collections.abc import Sequence
from dataclasses import dataclass

@dataclass(frozen=True)
class OpenAlexWork:
    """OpenAlexから取得した論文情報。"""

    title: str
    year: int | None
    cited_by_count: int
    doi: str | None
    url: str
    abstract: str | None


class OpenAlexError(Exception):
    """OpenAlex API呼び出し失敗。"""


class OpenAlexTimeoutError(OpenAlexError):
    """OpenAlex APIタイムアウト。"""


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