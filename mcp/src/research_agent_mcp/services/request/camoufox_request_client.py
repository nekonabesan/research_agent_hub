import asyncio
import logging

from pathlib import Path
from camoufox.async_api import AsyncCamoufox
from playwright.async_api import Response
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)

logger = logging.getLogger(__name__)

class CamoufoxRequestClient(RequestClient):

    def __init__(
        self,
        permitted_methods: list[str] = ["GET", "POST"],
    ) -> None:
        self.permitted_methods = permitted_methods

    async def _request(
        self,
        method: str,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:
        """
        Perform an HTTP request using Camoufox.

        Args:
            method (str): HTTP method (GET, POST, etc.)
            url (str): URL to request
            data (dict | None): Data to send in the request (for POST)

        Returns:
            RequestResponse: The response from the request

        Raises:
            RequestClientError: If the request fails or times out
        """
        # HTTPメソッドを大文字に変換
        method = method.upper()
        # サポートされていないHTTPメソッドの場合は例外を送出
        if method not in self.permitted_methods:
            raise NotImplementedError(f"Method {method} not implemented")
        # 境界層としてメソッド全体を囲い、Playwright固有の例外を翻訳する
        try:
            async with AsyncCamoufox(headless=True, humanize=True) as browser:
                # 新しいコンテキストを作成
                context = await browser.new_context(locale="ja-JP")
                try:
                    # 新しいページを作成
                    page = await context.new_page()
                    # GETの場合
                    if method == "GET":
                        response = await page.goto(
                            url,
                            wait_until="networkidle",
                            timeout=30000,
                        )
                        # レスポンスが存在しない場合は例外を送出
                        if response is None:
                            raise RequestClientError(f"No response returned from {url}")
                        # レスポンスが存在する場合はその内容を返す
                        return RequestResponse(
                            url=response.url,
                            status_code=response.status,
                            headers=dict(response.headers),
                            content=await response.body(),
                        )
                    # POSTの場合
                    response = await page.request.post(url=url, data=data)
                    return RequestResponse(
                        url=url,
                        status_code=response.status,
                        headers=dict(response.headers),
                        content=await response.body(),
                    )
                finally:
                    await context.close()
        except PlaywrightTimeoutError as e:
            logger.warning("Request timed out for %s: %s", url, e)
            raise RequestClientError(f"Request timed out: {url}") from e
        except PlaywrightError as e:
            logger.error("Playwright error during %s %s: %s", method, url, e)
            raise RequestClientError(f"Browser request failed: {e}") from e

    async def get(
        self,
        url: str,
    ) -> RequestResponse:
        """
        Perform a GET request using Camoufox.

        Args:
            url (str): URL to request

        Returns:
            RequestResponse: The response from the request

        Raises:
            RequestClientError: If the request fails or times out
        """
        # GETリクエストを実行
        return await self._request(
            method="GET",
            url=url,
        )

    async def post(
        self,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:
        """
        Perform a POST request using Camoufox.

        Args:
            url (str): URL to request
            data (dict | None): Data to send in the request

        Returns:
            RequestResponse: The response from the request

        Raises:
            RequestClientError: If the request fails or times out
        """
        # POSTリクエストを実行
        return await self._request(
            method="POST",
            url=url,
            data=data,
        )

    async def download(
        self,
        url: str,
    ) -> RequestResponse:
        """
        Perform a file download using Camoufox.

        Args:
            url (str): URL to download from

        Returns:
            RequestResponse: The response from the download

        Raises:
            RequestClientError: If the download fails or times out
        """
        response_body: bytes | None = None
        response_headers: dict[str, str] = {}
        response_status_code: int = 0
        # ダウンロード処理の初期化
        try:
            # ブラウザを起動してダウンロード処理を実行
            async with AsyncCamoufox(
                headless=True,
                humanize=True,
            ) as browser:
                # 新しいブラウザコンテキストを作成してダウンロードを許可
                context = await browser.new_context(
                    accept_downloads=True,
                    locale="ja-JP",
                )
                # 新しいページを作成してダウンロード処理を開始
                try:
                    page = await context.new_page()
                    # ページのレスポンスを処理するハンドラを定義
                    async def handle_response(response: Response) -> None:
                        nonlocal response_body, response_headers, response_status_code
                        # メインのページ遷移リクエストのみを対象にし、サブリソースでの上書きを防ぐ
                        if not response.request.is_navigation_request():
                            return
                        # リダイレクト中間レスポンス（3xx）はスキップ
                        if 300 <= response.status < 400:
                            return
                        # レスポンスハンドラをページに登録
                        response_status_code = response.status
                        response_headers = dict(response.headers)
                        # レスポンスボディを取得し、例外が発生した場合はログに記録
                        try:
                            response_body = await response.body()
                        except PlaywrightError as e:
                            logger.debug("Response body unavailable for %s: %s", response.url, e)
                    # ページのナビゲーションを開始してダウンロードを待機
                    page.on("response", handle_response)
                    # ダウンロードとページ遷移のタスクを作成
                    download_task = asyncio.create_task(
                        page.wait_for_event("download", timeout=30000)
                    )
                    # ダウンロードとページ遷移のタスクを作成
                    goto_task = asyncio.create_task(
                        page.goto(url, wait_until="networkidle", timeout=30000)
                    )
                    # ダウンロードとページ遷移の完了を待機するためのタスクを作成
                    try:
                        # ダウンロードとページ遷移の完了を待機
                        done, pending = await asyncio.wait(
                            [download_task, goto_task],
                            return_when=asyncio.FIRST_COMPLETED,
                        )
                        # パターン1: ファイルダウンロードイベントが発火した場合
                        if download_task in done and not download_task.exception():
                            download = download_task.result()
                            download_path = await download.path()
                            logger.warning(
                                "download_path=%s type=%s",
                                download_path,
                                type(download_path),
                            )
                            if download_path is None:
                                raise RequestClientError("Download path not found")

                            body = Path(download_path).read_bytes()
                            logger.warning(
                                "body_type=%s body_size=%s",
                                type(body),
                                len(body),
                            )
                            return RequestResponse(
                                url=download.url or url,
                                status_code=200,
                                headers={},
                                content=body,
                            )
                        # パターン2: 通常のレスポンス（インライン表示のPDFやHTML等）として完了した場合
                        await goto_task
                        if response_body is None:
                            await asyncio.sleep(3)
                        # レスポンスボディが取得できなかった場合はリトライを試みる
                        if response_body is None:
                            raise RequestClientError("Download response not captured")
                        # レスポンスボディが取得できた場合はそのまま返す
                        return RequestResponse(
                            url=url,
                            status_code=response_status_code,
                            headers=response_headers,
                            content=response_body,
                        )
                    finally:
                        # 未完了のタスクを確実にキャンセルし、完了を待機する
                        for task in (download_task, goto_task):
                            if not task.done():
                                task.cancel()
                        await asyncio.gather(
                            download_task, goto_task, return_exceptions=True
                        )
                finally:
                    # ブラウザコンテキストを閉じてリソースを解放
                    await context.close()
        except RequestClientError:
            logger.error("Request client error occurred for %s", url)
            raise
        except PlaywrightTimeoutError as e:
            logger.warning("Download timed out for %s: %s", url, e)
            raise RequestClientError(f"Download timed out: {url}") from e
        except PlaywrightError as e:
            logger.error("Playwright error during download %s: %s", url, e)
            raise RequestClientError(f"Download failed: {e}") from e