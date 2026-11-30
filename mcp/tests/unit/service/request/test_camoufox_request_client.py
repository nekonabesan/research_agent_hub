"""
make mcp-test-file tests/unit/service/request/test_camoufox_request_client.py
"""

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.request.camoufox_request_client import (
    CamoufoxRequestClient,
)
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)


class TestCamoufoxRequestClient(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.client = CamoufoxRequestClient()

    def _create_mock_browser_env(self) -> tuple[MagicMock, AsyncMock, MagicMock]:
        """AsyncCamoufox, context, page のモック一式を生成するヘルパー"""
        mock_page = MagicMock()
        mock_page.goto = AsyncMock()
        mock_page.request.post = AsyncMock()
        mock_page.wait_for_event = AsyncMock()
        mock_page.on = MagicMock()

        mock_context = AsyncMock()
        mock_context.new_page = AsyncMock(return_value=mock_page)
        mock_context.close = AsyncMock()

        mock_browser = MagicMock()
        mock_browser.new_context = AsyncMock(return_value=mock_context)

        mock_camoufox_cm = MagicMock()
        mock_camoufox_cm.__aenter__ = AsyncMock(return_value=mock_browser)
        mock_camoufox_cm.__aexit__ = AsyncMock(return_value=None)

        return mock_camoufox_cm, mock_context, mock_page

    def test_is_subclass_of_request_client(self) -> None:
        self.assertIsInstance(self.client, RequestClient)

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_get_request_success(self, mock_camoufox_cls: MagicMock) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm

        mock_response = MagicMock()
        mock_response.url = "https://example.com"
        mock_response.status = 200
        mock_response.headers = {"content-type": "text/html"}
        mock_response.body = AsyncMock(return_value=b"<html>Example</html>")
        mock_page.goto.return_value = mock_response

        result = await self.client.get("https://example.com")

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

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_get_request_no_response(self, mock_camoufox_cls: MagicMock) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm
        mock_page.goto.return_value = None

        with self.assertRaises(RequestClientError):
            await self.client.get("https://example.com")

        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_get_request_timeout_error(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm
        mock_page.goto.side_effect = PlaywrightTimeoutError("Timeout 30000ms exceeded")

        with self.assertRaises(RequestClientError):
            await self.client.get("https://example.com")

        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_get_request_playwright_error(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm
        mock_page.goto.side_effect = PlaywrightError("net::ERR_NAME_NOT_RESOLVED")

        with self.assertRaises(RequestClientError):
            await self.client.get("https://example.com")

        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_post_request_success(self, mock_camoufox_cls: MagicMock) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm

        mock_response = MagicMock()
        mock_response.status = 201
        mock_response.headers = {"content-type": "application/json"}
        mock_response.body = AsyncMock(return_value=b'{"status": "created"}')
        mock_page.request.post.return_value = mock_response

        payload = {"key": "value"}
        result = await self.client.post("https://example.comapi", data=payload)

        self.assertEqual(result.url, "https://example.comapi")
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.headers, {"content-type": "application/json"})
        self.assertEqual(result.content, b'{"status": "created"}')
        mock_page.request.post.assert_awaited_once_with(
            url="https://example.comapi",
            data=payload,
        )
        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_post_request_error(self, mock_camoufox_cls: MagicMock) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm
        mock_page.request.post.side_effect = PlaywrightError("Connection refused")

        with self.assertRaises(RequestClientError):
            await self.client.post("https://example.comapi", data={"key": "value"})

        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_download_via_download_event_success(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        """download イベントが先に完了した場合の正常系テスト"""
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm

        expected_bytes = b"%PDF-1.4 dummy pdf content"

        with tempfile.TemporaryDirectory() as tmp_dir:
            temp_file = Path(tmp_dir) / "sample.pdf"
            temp_file.write_bytes(expected_bytes)

            mock_download = MagicMock()
            mock_download.url = "https://example.comsample.pdf"
            mock_download.path = AsyncMock(return_value=str(temp_file))

            # download イベントは即座に完了し、goto は待機状態にする
            mock_page.wait_for_event = AsyncMock(return_value=mock_download)

            async def slow_goto(*args, **kwargs):
                await asyncio.sleep(10)

            mock_page.goto = AsyncMock(side_effect=slow_goto)

            result = await self.client.download("https://example.comsample.pdf")

        self.assertEqual(result.url, "https://example.comsample.pdf")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.content, expected_bytes)
        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_download_via_response_handler_success(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        """ダウンロードイベントが発生せず、インラインレスポンスとして取得できた場合のテスト"""
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm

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

        result = await self.client.download("https://example.cominline.pdf")

        self.assertEqual(result.url, "https://example.cominline.pdf")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers, {"content-type": "application/pdf"})
        self.assertEqual(result.content, b"inline-pdf-bytes")
        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.asyncio.sleep",
        new_callable=AsyncMock,
    )
    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_download_response_not_captured_raises_error(
        self,
        mock_camoufox_cls: MagicMock,
        mock_sleep: AsyncMock,
    ) -> None:
        """レスポンスボディが取得できなかった場合に RequestClientError を送出するか検証"""
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
