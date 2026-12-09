import asyncio
import logging

from functools import partial
from pathlib import Path

from playwright.async_api import Download
from playwright.async_api import Page
from playwright.async_api import Response
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.models.camoufox.request_models import (
    DownloadFlowResult,
    ValidationStatus,
)
from research_agent_mcp.validators.xml_validator import XMLValidator
from research_agent_mcp.services.request.camoufox.request_service import (
    CamoufoxRequestClient,
)
from research_agent_mcp.services.request.request_client import RequestClientError

logger = logging.getLogger(__name__)

class CamoufoxDownloadService(CamoufoxRequestClient):
    DOWNLOAD_TIMEOUT_SEC = 30
    
    def __init__(
        self,
        download_timeout_sec: float = 30,
        page_timeout_ms: int = 30_000,
    ) -> None:
        super().__init__(page_timeout_ms=page_timeout_ms)
        self.xml_validator = XMLValidator()
        self.DOWNLOAD_TIMEOUT_SEC = download_timeout_sec

    @staticmethod
    async def _to_response(
        response: Response,
    ) -> RequestResponse:
        return RequestResponse(
            url=response.url,
            status_code=response.status,
            headers=dict(response.headers),
            content=await response.body(),
        )

    @staticmethod
    def _is_download_starting_error(
        exc: BaseException,
    ) -> bool:
        return (
            isinstance(exc, PlaywrightError)
            and "Download is starting" in str(exc)
        )

    async def _execute_download_flow(
        self,
        page: Page,
        url: str,
    ) -> RequestResponse:
        try:
            # メインフレームのレスポンスを受け取るためのFutureを作成する
            response_future: asyncio.Future[Response] = (
                asyncio.get_running_loop().create_future()
            )
            # メインフレームのレスポンスを受け取るためのFutureを作成する
            handler = partial(
                self._on_main_frame_response,
                page=page,
                future=response_future,
            )
            # メインフレームのレスポンスを取得するためのリスナーを登録する
            page.on("response", handler)
            # ダウンロードイベントの待機を開始する
            download_task: asyncio.Task[Download] = (
                asyncio.create_task(
                    page.wait_for_event(
                        "download",
                        timeout=self.PAGE_TIMEOUT_MS,
                    )
                )
            )
            # ページ遷移を開始する
            goto_task: asyncio.Task[Response | None] = (
                asyncio.create_task(
                    page.goto(
                        url,
                        wait_until="networkidle",
                        timeout=self.PAGE_TIMEOUT_MS,
                    )
                )
            )
            # ダウンロードの完了を待つ
            result = await self._wait_for_download(
                download_task,
                goto_task,
                response_future,
                url,
            )
            # ダウンロード結果をRequestResponseに変換する
            return await self._download_result_to_response(
                result,
                url,
            )
        except PlaywrightTimeoutError as e:
            logger.exception("Request timed out for: %s: %s", url, e)
            raise RequestClientError(f"Request timed out: {url}: {e}") from e
        except PlaywrightError as e:
            logger.exception("Playwright error during download %s: %s", url, e)
            raise RequestClientError(f"Browser request failed: {url}: {e}") from e
        finally:
            # レスポンスイベントのリスナーを解除する
            page.remove_listener("response", handler)
            # ダウンロードとページ遷移のタスクをキャンセルする
            for task in (download_task, goto_task):
                if not task.done():
                    task.cancel()
            # キャンセルされたタスクが完了するのを待ってから、レスポンスのFutureをクリーンアップする
            await asyncio.gather(
                download_task, 
                goto_task, 
                return_exceptions=True
            )
            # レスポンスのFutureが未完了の場合はキャンセルする
            if not response_future.done():
                response_future.cancel()

    async def _wait_for_download(
        self,
        download_task: asyncio.Task[Download],
        goto_task: asyncio.Task[Response | None],
        response_future: asyncio.Future[Response],
        url: str,
    ) -> DownloadFlowResult:
        done, _ = await asyncio.wait(
            [download_task, goto_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        # 両方同時完了した場合も download を優先する
        if download_task in done:
            # ダウンロードタスクがキャンセルされた場合はエラーにする
            if download_task.cancelled():
                raise RequestClientError(
                    f"Download cancelled: {url}"
                )

            # ダウンロードタスクの例外を確認する
            exc = download_task.exception()
            if exc is not None:
                raise RequestClientError(
                    f"Download failed: {url}"
                ) from exc
            # ダウンロード開始時のナビゲーションエラー以外は再送出する
            self._raise_unexpected_navigation_error(
                goto_task
            )
            # ダウンロードとレスポンスを返す
            return DownloadFlowResult(
                download=await download_task,
                response=await asyncio.wait_for(
                    response_future,
                    timeout=self.DOWNLOAD_TIMEOUT_SEC,
                ),
            )
        # ナビゲーションが先に完了した場合はレスポンスを返す
        if goto_task in done:
            # ナビゲーションの結果を取得する
            try:
                # ナビゲーションの結果を取得する
                response = await goto_task
            except PlaywrightError as exc:
                # ダウンロード開始時のエラーはダウンロード結果を返す
                if self._is_download_starting_error(exc):
                    return DownloadFlowResult(
                        download=await download_task,
                        response=await asyncio.wait_for(
                            response_future,
                            timeout=self.DOWNLOAD_TIMEOUT_SEC,
                        ),
                    )
                raise RequestClientError(
                    f"Navigation failed: {url}: {exc}"
                ) from exc
            # レスポンスが取得できない場合はエラーを送出する
            if response is None:
                raise RequestClientError(
                    f"No response returned from {url}"
                )
            # ダウンロードがない場合はレスポンスのみを返す
            return DownloadFlowResult(
                response=response,
                download=None,
            )
        # どちらのタスクも完了していない場合はエラーを送出する
        raise RequestClientError(
            f"Download event not captured: {url}"
        )


    @staticmethod
    def _on_main_frame_response(
        response: Response,
        *,
        page: Page,
        future: asyncio.Future[Response],
    ) -> None:
        if (
            response.request.is_navigation_request()
            and response.frame == page.main_frame
            and not 300 <= response.status < 400
            and not future.done()
        ):
            future.set_result(response)

    async def _download_result_to_response(
        self,
        result: DownloadFlowResult,
        url: str,
    ) -> RequestResponse:
        try:
            # ダウンロードがない場合は、通常のレスポンス変換を行う
            if result.download is None:
                return await self._to_response(
                    result.response
                )
            # ダウンロードファイルのパスを取得する
            download_path = await asyncio.wait_for(
                result.download.path(),
                timeout=self.DOWNLOAD_TIMEOUT_SEC,
            )
            # ダウンロードパスが取得できない場合はエラーを送出する
            if download_path is None:
                raise RequestClientError(
                    "Download path not found"
                )
            # ダウンロードファイルの内容を読み込む            
            body = Path(download_path).read_bytes()
            # ダウンロードファイルの内容をレスポンスとして返す
            return RequestResponse( 
                url=result.response.url,
                status_code=result.response.status,
                headers=dict(result.response.headers),
                content=body,
            )
        except OSError as e:
            logger.exception("Could not read downloaded file: %s", url)
            raise RequestClientError(f"Could not read downloaded file: {url}") from e
        except Exception as e:
            logger.exception("Download failed: %s", url)
            raise RequestClientError(f"Download failed: {url}") from e

        
    def _raise_unexpected_navigation_error(
        self,
        task: asyncio.Task[Response | None],
    ) -> None:
        # ナビゲーションタスクが未完了またはキャンセル済みの場合は何もしない
        if not task.done() or task.cancelled():
            return
        # タスクの例外を取得する
        e = task.exception()
        # ダウンロード開始時のエラー以外は再送出する
        if (
            e is not None
            and not self._is_download_starting_error(e)
        ):
            raise e

    async def download(
        self,
        url: str,
    ) -> RequestResponse:
        try:
            # ダウンロードを許可したページを開く
            async with self._open_page(
                accept_downloads=True,
            ) as page:
                # ダウンロードフローを実行する  
                response = await self._execute_download_flow(page, url)
                # XMLレスポンスの場合は内容を検証する
                result = self.xml_validator.validate(response)
                if result.status == ValidationStatus.INVALID:
                    raise RequestClientError(
                        result.error_message
                        or "Invalid XML response"
                    )
                # レスポンスを返す
                return response
        except RequestClientError as e:
            logger.error("Request client error occurred for %s", url)
            raise
        except PlaywrightTimeoutError as e:
            logger.warning("Download timed out for %s: %s", url, e)
            raise RequestClientError(f"Download timed out: {url}") from e
        except asyncio.TimeoutError as e:
            logger.warning("Download timed out for %s: %s", url, e)
            raise RequestClientError(f"Download timed out: {url}") from e
        except PlaywrightError as e:
            logger.error("Playwright error during download %s: %s", url, e)
            raise RequestClientError(f"Download failed: {url}") from e
