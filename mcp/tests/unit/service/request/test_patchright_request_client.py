"""
make mcp-test-file tests/unit/service/request/test_patchright_request_client.py
"""

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from patchright.async_api import (
    Error as PatchrightError,
    TimeoutError as PatchrightTimeoutError,
)

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.request.patchright_request_client import (
    PatchrightRequestClient,
)
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)


class TestPatchrightRequestClient(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.client = PatchrightRequestClient()

    def _create_mock_playwright_env(
        self,
    ) -> tuple[MagicMock, AsyncMock, AsyncMock, MagicMock]:
        """async_playwright, browser, context, page のモック一式を生成するヘルパー"""
        mock_page = MagicMock()
        mock_page.goto = AsyncMock()
        mock_page.request.post = AsyncMock()
        mock_page.wait_for_event = AsyncMock()
        mock_page.on = MagicMock()

        mock_context = AsyncMock()
        mock_context.new_page = AsyncMock(return_value=mock_page)
        mock_context.close = AsyncMock()

        mock_browser = AsyncMock()
        mock_browser.new_context = AsyncMock(return_value=mock_context)
        mock_browser.close = AsyncMock()

        mock_playwright = MagicMock()
        mock_playwright.chromium.launch = AsyncMock(return_value=mock_browser)

        mock_pw_cm = MagicMock()
        mock_pw_cm.__aenter__ = AsyncMock(return_value=mock_playwright)
        mock_pw_cm.__aexit__ = AsyncMock(return_value=None)

        return mock_pw_cm, mock_browser, mock_context, mock_page

    def test_is_subclass_of_request_client(self) -> None:
        self.assertIsInstance(self.client, RequestClient)

    @patch(
        "research_agent_mcp.services.request.patchright_request_client.async_playwright"
    )
    async def test_get_request_success(self, mock_async_pw: MagicMock) -> None:
        mock_cm, mock_browser, mock_context, mock_page = (
            self._create_mock_playwright_env()
        )
        mock_async_pw.return_value = mock_cm

        mock_response = MagicMock()
        mock_response.url = "https://example.com"
        mock_response.status = 200
        mock_response.headers = {"content-type": "text/html"}
        mock_response.body = AsyncMock(return_value=b"<html>Example</html>")
        mock_page.goto.return_value = mock_response

        result = await self.client.get(url="https://example.com")

        self.assertIsInstance(result, RequestResponse)
        self.assertEqual(result.url, "https://example.com")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers, {"content-type": "text/html"})
        self.assertEqual(result.content, b"<html>Example</html>")
        mock_page.goto.assert_awaited_once_with(
            "https://example.com",
            wait_until="networkidle",
            timeout=30000,
        )
        mock_context.close.assert_awaited_once()
        mock_browser.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.patchright_request_client.async_playwright"
    )
    async def test_get_request_no_response(self, mock_async_pw: MagicMock) -> None:
        mock_cm, mock_browser, mock_context, mock_page = (
            self._create_mock_playwright_env()
        )
        mock_async_pw.return_value = mock_cm
        mock_page.goto.return_value = None

        with self.assertRaises(RequestClientError):
            await self.client.get(url="https://example.com")

        mock_context.close.assert_awaited_once()
        mock_browser.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.patchright_request_client.async_playwright"
    )
    async def test_get_request_timeout_error(self, mock_async_pw: MagicMock) -> None:
        mock_cm, mock_browser, mock_context, mock_page = (
            self._create_mock_playwright_env()
        )
        mock_async_pw.return_value = mock_cm
        mock_page.goto.side_effect = PatchrightTimeoutError("Timeout 30000ms exceeded")

        with self.assertRaises(RequestClientError):
            await self.client.get(url="https://example.com")

        mock_context.close.assert_awaited_once()
        mock_browser.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.patchright_request_client.async_playwright"
    )
    async def test_get_request_patchright_error(
        self, mock_async_pw: MagicMock
    ) -> None:
        mock_cm, mock_browser, mock_context, mock_page = (
            self._create_mock_playwright_env()
        )
        mock_async_pw.return_value = mock_cm
        mock_page.goto.side_effect = PatchrightError("net::ERR_NAME_NOT_RESOLVED")

        with self.assertRaises(RequestClientError):
            await self.client.get(url="https://example.com")

        mock_context.close.assert_awaited_once()
        mock_browser.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.patchright_request_client.async_playwright"
    )
    async def test_post_request_success(self, mock_async_pw: MagicMock) -> None:
        mock_cm, mock_browser, mock_context, mock_page = (
            self._create_mock_playwright_env()
        )
        mock_async_pw.return_value = mock_cm

        mock_response = MagicMock()
        mock_response.status = 201
        mock_response.headers = {"content-type": "application/json"}
        mock_response.body = AsyncMock(return_value=b'{"status": "created"}')
        mock_page.request.post.return_value = mock_response

        payload = {"key": "value"}
        result = await self.client.post(url="https://example.comapi", data=payload)

        self.assertEqual(result.url, "https://example.comapi")
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.headers, {"content-type": "application/json"})
        self.assertEqual(result.content, b'{"status": "created"}')
        mock_page.request.post.assert_awaited_once_with(
            url="https://example.comapi",
            data=payload,
        )
        mock_context.close.assert_awaited_once()
        mock_browser.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.patchright_request_client.async_playwright"
    )
    async def test_post_request_error(self, mock_async_pw: MagicMock) -> None:
        mock_cm, mock_browser, mock_context, mock_page = (
            self._create_mock_playwright_env()
        )
        mock_async_pw.return_value = mock_cm
        mock_page.request.post.side_effect = PatchrightError("Connection refused")

        with self.assertRaises(RequestClientError):
            await self.client.post(url="https://example.comapi", data={"key": "value"})

        mock_context.close.assert_awaited_once()
        mock_browser.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.patchright_request_client.async_playwright"
    )
    async def test_download_via_download_event_success(
        self, mock_async_pw: MagicMock
    ) -> None:
        """download イベントが先に完了した場合の正常系テスト"""
        mock_cm, mock_browser, mock_context, mock_page = (
            self._create_mock_playwright_env()
        )
        mock_async_pw.return_value = mock_cm

        expected_bytes = b"%PDF-1.4 dummy pdf content"

        with tempfile.TemporaryDirectory() as tmp_dir:
            temp_file = Path(tmp_dir) / "sample.pdf"
            temp_file.write_bytes(expected_bytes)

            mock_download = MagicMock()
            mock_download.url = "https://example.comsample.pdf"
            mock_download.path = AsyncMock(return_value=str(temp_file))

            mock_page.wait_for_event = AsyncMock(return_value=mock_download)

            async def slow_goto(*args, **kwargs):
                await asyncio.sleep(10)

            mock_page.goto = AsyncMock(side_effect=slow_goto)

            result = await self.client.download(url="https://example.comsample.pdf")

        self.assertEqual(result.url, "https://example.comsample.pdf")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.content, expected_bytes)
        mock_context.close.assert_awaited_once()
        mock_browser.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.patchright_request_client.async_playwright"
    )
    async def test_download_via_response_handler_success(
        self, mock_async_pw: MagicMock
    ) -> None:
        """ダウンロードイベントが発生せず、インラインレスポンスとして取得できた場合のテスト"""
        mock_cm, mock_browser, mock_context, mock_page = (
            self._create_mock_playwright_env()
        )
        mock_async_pw.return_value = mock_cm

        registered_handlers: dict[str, object] = {}

        def capture_on(event: str, handler: object) -> None:
            registered_handlers[event] = handler

        mock_page.on.side_effect = capture_on

        async def slow_wait_for_event(*args, **kwargs):
            await asyncio.sleep(10)

        mock_page.wait_for_event = AsyncMock(side_effect=slow_wait_for_event)

        async def goto_and_emit_response(*args, **kwargs):
            handler = registered_handlers["response"]
            mock_resp = MagicMock()
            mock_resp.url = "https://example.cominline.pdf"
            mock_resp.status = 200
            mock_resp.headers = {"content-type": "application/pdf"}
            mock_resp.request.is_navigation_request.return_value = True
            mock_resp.body = AsyncMock(return_value=b"inline-pdf-bytes")
            await handler(mock_resp)
            return mock_resp

        mock_page.goto = AsyncMock(side_effect=goto_and_emit_response)

        result = await self.client.download(url="https://example.cominline.pdf")
        self.assertEqual(result.url, "https://example.cominline.pdf")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers, {"content-type": "application/pdf"})
        self.assertEqual(result.content, b"inline-pdf-bytes")
        mock_context.close.assert_awaited_once()
        mock_browser.close.assert_awaited_once()
        
    @patch(
        "research_agent_mcp.services.request.patchright_request_client.asyncio.sleep",
        new_callable=AsyncMock,
    )
    @patch(
        "research_agent_mcp.services.request.patchright_request_client.async_playwright"
    )
    async def test_download_response_not_captured_raises_error(
        self,
        mock_async_pw: MagicMock,
        mock_sleep: AsyncMock,
    ) -> None:
        """レスポンスボディが取得できなかった場合に RequestClientError を送出するか検証"""
        mock_cm, mock_browser, mock_context, mock_page = (
            self._create_mock_playwright_env()
        )
        mock_async_pw.return_value = mock_cm

        # asyncio.sleep のモック化に影響されないよう、未完了の Future で待機させる
        async def never_resolving_event(*args, **kwargs):
            await asyncio.get_running_loop().create_future()

        mock_page.wait_for_event = AsyncMock(side_effect=never_resolving_event)
        mock_page.goto = AsyncMock(return_value=None)

        with self.assertRaises(RequestClientError):
            await self.client.download(url="https://example.com")

        mock_sleep.assert_awaited_once_with(3)
        mock_context.close.assert_awaited_once()
        mock_browser.close.assert_awaited_once()


    @patch(
        "research_agent_mcp.services.request.patchright_request_client.async_playwright"
    )
    async def test_download_pdf_when_goto_raises_download_starting(
        self,
        mock_async_pw: MagicMock,
    ) -> None:
        """
        arXiv等のPDF URLへ遷移した際に

        Page.goto: Download is starting

        が発生するケースを再現する。
        """

        mock_cm, mock_browser, mock_context, mock_page = (
            self._create_mock_playwright_env()
        )

        mock_async_pw.return_value = mock_cm

        async def never_resolving_event(*args, **kwargs):
            await asyncio.get_running_loop().create_future()

        mock_page.wait_for_event = AsyncMock(
            side_effect=never_resolving_event,
        )

        mock_page.goto = AsyncMock(
            side_effect=PatchrightError(
                "Page.goto: Download is starting"
            )
        )

        with self.assertRaises(RequestClientError) as context:
            await self.client.download(
                url="https://arxiv.org/pdf/2010.13154"
            )

        self.assertIn(
            "Download failed",
            str(context.exception),
        )

        mock_context.close.assert_awaited_once()
        mock_browser.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.patchright_request_client.async_playwright"
    )
    async def test_download_event_wins_when_goto_raises_download_starting(
        self,
        mock_async_pw: MagicMock,
    ) -> None:
        """
        実運用で発生していると考えられるケース。

        - downloadイベントは正常発火
        - page.goto() は
            "Page.goto: Download is starting"
        を送出

        この場合でも download イベント経由で
        PDF取得できるべきかを検証する。
        """

        mock_cm, mock_browser, mock_context, mock_page = (
            self._create_mock_playwright_env()
        )

        mock_async_pw.return_value = mock_cm

        expected_bytes = b"%PDF-1.4"

        with tempfile.TemporaryDirectory() as tmp_dir:
            temp_file = Path(tmp_dir) / "paper.pdf"
            temp_file.write_bytes(expected_bytes)

            mock_download = MagicMock()
            mock_download.url = "https://arxiv.org/pdf/2010.13154"
            mock_download.path = AsyncMock(
                return_value=str(temp_file)
            )

            async def immediate_download(*args, **kwargs):
                return mock_download

            async def goto_download_starting(*args, **kwargs):
                await asyncio.sleep(0.01)
                raise PatchrightError(
                    "Page.goto: Download is starting"
                )

            mock_page.wait_for_event = AsyncMock(
                side_effect=immediate_download,
            )

            mock_page.goto = AsyncMock(
                side_effect=goto_download_starting,
            )

            result = await self.client.download(
                url="https://arxiv.org/pdf/2010.13154"
            )

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.content, expected_bytes)
        self.assertEqual(
            result.url,
            "https://arxiv.org/pdf/2010.13154",
        )

        mock_context.close.assert_awaited_once()
        mock_browser.close.assert_awaited_once()