import logging

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from camoufox.async_api import AsyncCamoufox
from playwright.async_api import BrowserContext
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)

logger = logging.getLogger(__name__)

class CamoufoxRequestClient(RequestClient):
    PAGE_TIMEOUT_MS = 30_000
    LOCALE = "ja-JP"

    def __init__(
        self,
        page_timeout_ms: int = 30_000,
    ) -> None:
        super().__init__()
        self.PAGE_TIMEOUT_MS = page_timeout_ms

    def _request(
        self, 
        method: str,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:
        return super()._request(method, url, data)

    def download(
        self,
        url: str,
    ) -> RequestResponse:
        return super().download(url)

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

    async def get(
        self,
        url: str,
    ) -> RequestResponse:
        try:
            async with self._open_page() as page:
                response = await page.goto(
                    url,
                    wait_until="networkidle",
                    timeout=self.PAGE_TIMEOUT_MS,
                )
                if response is None:
                    raise RequestClientError(
                        f"No response received for {url}"
                    )
            return RequestResponse(
                url=response.url,
                status_code=response.status,
                headers=dict(response.headers),
                content=await response.body(),
            )
        except PlaywrightTimeoutError as e:
            logger.exception("Request timed out for: %s: %s", url, e)
            raise RequestClientError(f"Request timed out: {url}: {e}") from e
        except PlaywrightError as e:
            logger.exception("Playwright error during GET %s: %s", url, e)
            raise RequestClientError(f"Browser request failed: {url}: {e}") from e

    async def post(
        self,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:
        try:
            async with self._open_page() as page:
                response = await page.request.post(
                    url=url,
                    data=data,
                    timeout=self.PAGE_TIMEOUT_MS,
                )
                return RequestResponse(
                    url=response.url,
                    status_code=response.status,
                    headers=dict(response.headers),
                    content=await response.body(),
                )
        except PlaywrightTimeoutError as e:
            logger.exception("Request timed out for: %s: %s", url, e)
            raise RequestClientError(f"Request timed out: {url}: {e}") from e
        except PlaywrightError as e:
            logger.exception("Playwright error during POST %s: %s", url, e)
            raise RequestClientError(f"Browser request failed: {url}: {e}") from e