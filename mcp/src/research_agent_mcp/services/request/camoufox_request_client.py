import asyncio
import logging
import xml.etree.ElementTree as ET

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from camoufox.async_api import AsyncCamoufox
from playwright.async_api import BrowserContext
from playwright.async_api import Download
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page
from playwright.async_api import Response
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)

logger = logging.getLogger(__name__)


@dataclass(slots=True, frozen=True)
class DownloadFlowResult:
    response: Response
    download: Download | None


class CamoufoxRequestClient(RequestClient):

    PAGE_TIMEOUT_MS = 30_000
    DOWNLOAD_TIMEOUT_SEC = 30
    LOCALE = "ja-JP"

    def __init__(
        self,
        permitted_methods: list[str] | None = None,
    ) -> None:
        self.permitted_methods = permitted_methods or [
            "GET",
            "POST",
        ]

    @asynccontextmanager
    async def _open_page(
        self,
        *,
        accept_downloads: bool = False,
    ) -> AsyncGenerator[Page, None]:

        async with AsyncCamoufox(
            headless=True,
            humanize=True,
        ) as browser:

            if isinstance(browser, BrowserContext):
                raise RequestClientError(
                    "Expected a browser, got a persistent context"
                )

            context = await browser.new_context(
                locale=self.LOCALE,
                accept_downloads=accept_downloads,
            )

            try:
                yield await context.new_page()
            finally:
                await context.close()

    async def _request(
        self,
        method: str,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:

        method = method.upper()

        if method not in self.permitted_methods:
            raise RequestClientError(
                f"Unsupported HTTP method: {method}"
            )

        try:
            async with self._open_page() as page:

                if method == "GET":
                    return await self._get(
                        page,
                        url,
                    )

                if method == "POST":
                    return await self._post(
                        page,
                        url,
                        data,
                    )

                raise RequestClientError(
                    f"Unsupported HTTP method: {method}"
                )

        except PlaywrightTimeoutError as exc:
            logger.warning(
                "Request timed out for %s: %s",
                url,
                exc,
            )

            raise RequestClientError(
                f"Request timed out: {url}"
            ) from exc

        except PlaywrightError as exc:
            logger.error(
                "Playwright error during %s %s: %s",
                method,
                url,
                exc,
            )

            raise RequestClientError(
                f"Browser request failed: {exc}"
            ) from exc

    async def _get(
        self,
        page: Page,
        url: str,
    ) -> RequestResponse:

        response = await page.goto(
            url,
            wait_until="networkidle",
            timeout=self.PAGE_TIMEOUT_MS,
        )

        if response is None:
            raise RequestClientError(
                f"No response returned from {url}"
            )

        return await self._to_response(response)

    async def _post(
        self,
        page: Page,
        url: str,
        data: dict | None,
    ) -> RequestResponse:

        response = await page.request.post(
            url=url,
            data=data,
        )

        return RequestResponse(
            url=url,
            status_code=response.status,
            headers=dict(response.headers),
            content=await response.body(),
        )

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

    async def get(
        self,
        url: str,
    ) -> RequestResponse:
        return await self._request(
            method="GET",
            url=url,
        )

    async def post(
        self,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:
        return await self._request(
            method="POST",
            url=url,
            data=data,
        )

    async def download(
        self,
        url: str,
    ) -> RequestResponse:

        try:
            async with self._open_page(
                accept_downloads=True,
            ) as page:

                response = await self._execute_download_flow(
                    page,
                    url,
                )

                self._validate_xml_if_needed(
                    response,
                    url,
                )

                return response

        except RequestClientError:
            logger.error(
                "Request client error occurred for %s",
                url,
            )
            raise

        except (
            TimeoutError,
            PlaywrightTimeoutError,
        ) as exc:

            logger.warning(
                "Download timed out for %s: %s",
                url,
                exc,
            )

            raise RequestClientError(
                f"Download timed out: {url}"
            ) from exc

        except PlaywrightError as exc:

            logger.error(
                "Playwright error during download %s: %s",
                url,
                exc,
            )

            raise RequestClientError(
                f"Download failed: {exc}"
            ) from exc

    async def _execute_download_flow(
        self,
        page: Page,
        url: str,
    ) -> RequestResponse:

        response_future: asyncio.Future[Response] = (
            asyncio.get_running_loop().create_future()
        )

        handler = partial(
            self._on_main_frame_response,
            page=page,
            future=response_future,
        )

        page.on("response", handler)

        download_task: asyncio.Task[Download] = (
            asyncio.create_task(
                page.wait_for_event(
                    "download",
                    timeout=self.PAGE_TIMEOUT_MS,
                )
            )
        )

        goto_task: asyncio.Task[Response | None] = (
            asyncio.create_task(
                page.goto(
                    url,
                    wait_until="networkidle",
                    timeout=self.PAGE_TIMEOUT_MS,
                )
            )
        )

        try:

            result = await self._wait_for_download(
                download_task,
                goto_task,
                response_future,
                url,
            )

            return await self._download_result_to_response(
                result,
                url,
            )

        finally:

            page.remove_listener(
                "response",
                handler,
            )

            for task in (
                download_task,
                goto_task,
            ):
                if not task.done():
                    task.cancel()

            await asyncio.gather(
                download_task,
                goto_task,
                return_exceptions=True,
            )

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

        #
        # goto優先
        #
        if goto_task in done:

            try:
                response = await goto_task

            except PlaywrightError as exc:

                if not self._is_download_starting_error(exc):
                    raise RequestClientError(
                        f"Navigation failed: {url}"
                    ) from exc

                return DownloadFlowResult(
                    download=await download_task,
                    response=await asyncio.wait_for(
                        response_future,
                        timeout=self.DOWNLOAD_TIMEOUT_SEC,
                    ),
                )

            if response is None:
                raise RequestClientError(
                    f"No response returned from {url}"
                )

            return DownloadFlowResult(
                response=response,
                download=None,
            )

        #
        # download先行
        #
        if download_task in done:

            if download_task.cancelled():
                raise RequestClientError(
                    f"Download cancelled: {url}"
                )

            exc = download_task.exception()

            if exc:
                raise RequestClientError(
                    f"Download failed: {url}"
                ) from exc

            self._raise_unexpected_navigation_error(
                goto_task
            )

            return DownloadFlowResult(
                download=await download_task,
                response=await asyncio.wait_for(
                    response_future,
                    timeout=self.DOWNLOAD_TIMEOUT_SEC,
                ),
            )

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

    @staticmethod
    def _is_download_starting_error(
        exc: BaseException,
    ) -> bool:
        return (
            isinstance(exc, PlaywrightError)
            and "Download is starting" in str(exc)
        )

    def _raise_unexpected_navigation_error(
        self,
        task: asyncio.Task[Response | None],
    ) -> None:

        if not task.done() or task.cancelled():
            return

        exc = task.exception()

        if (
            exc is not None
            and not self._is_download_starting_error(exc)
        ):
            raise exc

    async def _download_result_to_response(
        self,
        result: DownloadFlowResult,
        url: str,
    ) -> RequestResponse:

        if result.download is None:
            return await self._to_response(
                result.response
            )

        download_path = await asyncio.wait_for(
            result.download.path(),
            timeout=self.DOWNLOAD_TIMEOUT_SEC,
        )

        if download_path is None:
            raise RequestClientError(
                "Download path not found"
            )

        try:
            body = Path(
                download_path
            ).read_bytes()

        except OSError as exc:
            raise RequestClientError(
                f"Could not read downloaded file: {url}"
            ) from exc

        return RequestResponse(
            url=result.response.url,
            status_code=result.response.status,
            headers=dict(result.response.headers),
            content=body,
        )

    @staticmethod
    def _validate_xml_if_needed(
        response: RequestResponse,
        url: str,
    ) -> None:

        content_type = next(
            (
                value.split(";", 1)[0]
                .strip()
                .lower()
                for name, value in response.headers.items()
                if name.lower() == "content-type"
            ),
            "",
        )

        if not (
            200 <= response.status_code < 300
        ):
            return

        if not (
            content_type in (
                "application/xml",
                "text/xml",
            )
            or content_type.endswith("+xml")
        ):
            return

        try:
            ET.fromstring(response.content)

        except (
            ET.ParseError,
            LookupError,
            ValueError,
        ) as exc:
            raise RequestClientError(
                f"Invalid XML response: {url}"
            ) from exc