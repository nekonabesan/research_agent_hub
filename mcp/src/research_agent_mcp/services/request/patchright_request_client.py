import asyncio
import logging
from pathlib import Path

from patchright.async_api import (
    Error as PatchrightError,
    Response,
    TimeoutError as PatchrightTimeoutError,
    async_playwright,
)

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)

logger = logging.getLogger(__name__)


class PatchrightRequestClient(RequestClient):

    async def _request(
        self,
        method: str,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:
        method = method.upper()
        if method not in ("GET", "POST"):
            raise NotImplementedError(f"Method {method} not implemented")

        try:
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=True)
                try:
                    context = await browser.new_context(locale="ja-JP")
                    try:
                        page = await context.new_page()

                        if method == "GET":
                            response = await page.goto(
                                url,
                                wait_until="networkidle",
                                timeout=30000,
                            )
                            if response is None:
                                raise RequestClientError(
                                    f"No response returned from {url}"
                                )

                            return RequestResponse(
                                url=response.url,
                                status_code=response.status,
                                headers=dict(response.headers),
                                content=await response.body(),
                            )

                        # POST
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
                    finally:
                        await context.close()
                finally:
                    await browser.close()

        except RequestClientError:
            raise
        except PatchrightTimeoutError as e:
            logger.warning("Patchright request timed out for %s: %s", url, e)
            raise RequestClientError(f"Request timed out: {url}") from e
        except PatchrightError as e:
            logger.error("Patchright error during %s %s: %s", method, url, e)
            raise RequestClientError(f"Browser request failed: {e}") from e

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
        response_body: bytes | None = None
        response_headers: dict[str, str] = {}
        response_status_code: int = 0

        try:
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=True)
                try:
                    context = await browser.new_context(
                        accept_downloads=True,
                        locale="ja-JP",
                    )
                    try:
                        page = await context.new_page()

                        async def handle_response(response: Response) -> None:
                            nonlocal response_body, response_headers, response_status_code
                            if not response.request.is_navigation_request():
                                return
                            if 300 <= response.status < 400:
                                return

                            response_status_code = response.status
                            response_headers = dict(response.headers)
                            try:
                                response_body = await response.body()
                            except PatchrightError as e:
                                logger.debug(
                                    "Response body unavailable for %s: %s",
                                    response.url,
                                    e,
                                )

                        page.on("response", handle_response)

                        download_task = asyncio.create_task(
                            page.wait_for_event("download", timeout=30000)
                        )
                        goto_task = asyncio.create_task(
                            page.goto(url, wait_until="networkidle", timeout=30000)
                        )

                        try:
                            done, _ = await asyncio.wait(
                                [download_task, goto_task],
                                return_when=asyncio.FIRST_COMPLETED,
                            )

                            if (
                                download_task in done
                                and not download_task.exception()
                            ):
                                download = download_task.result()
                                download_path = await download.path()

                                if download_path is None:
                                    raise RequestClientError("Download path not found")

                                body = Path(download_path).read_bytes()
                                return RequestResponse(
                                    url=download.url or url,
                                    status_code=200,
                                    headers={},
                                    content=body,
                                )

                            await goto_task

                            if response_body is None:
                                await asyncio.sleep(3)

                            if response_body is None:
                                raise RequestClientError(
                                    "Download response not captured"
                                )

                            return RequestResponse(
                                url=url,
                                status_code=response_status_code,
                                headers=response_headers,
                                content=response_body,
                            )
                        finally:
                            for task in (download_task, goto_task):
                                if not task.done():
                                    task.cancel()
                            await asyncio.gather(
                                download_task, goto_task, return_exceptions=True
                            )
                    finally:
                        await context.close()
                finally:
                    await browser.close()

        except RequestClientError:
            raise
        except PatchrightTimeoutError as e:
            logger.warning("Patchright download timed out for %s: %s", url, e)
            raise RequestClientError(f"Download timed out: {url}") from e
        except PatchrightError as e:
            logger.error("Patchright error during download %s: %s", url, e)
            raise RequestClientError(f"Download failed: {e}") from e
