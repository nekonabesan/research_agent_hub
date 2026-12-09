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

    async def _wait_forever(self, *args, **kwargs) -> None:
        await asyncio.Event().wait()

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
    async def test_context_closed_when_page_creation_fails(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        for operation in (self.client.get, self.client.download):
            with self.subTest(operation=operation.__name__):
                mock_cm, mock_context, _ = self._create_mock_browser_env()
                mock_camoufox_cls.return_value = mock_cm
                mock_context.new_page.side_effect = PlaywrightError("Page failed")

                with self.assertRaises(RequestClientError):
                    await operation("https://example.com")

                mock_context.close.assert_awaited_once()
                mock_cm.__aexit__.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_download_cancels_pending_event_task(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm
        cancelled = asyncio.Event()

        async def wait_for_event(*args, **kwargs):
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        response = MagicMock()
        response.url = "https://example.com/paper"
        response.status = 200
        response.headers = {"content-type": "application/pdf"}
        response.body = AsyncMock(return_value=b"%PDF-1.4")
        mock_page.goto.return_value = response
        mock_page.wait_for_event.side_effect = wait_for_event

        result = await self.client.download(response.url)

        self.assertEqual(result.content, b"%PDF-1.4")
        self.assertTrue(cancelled.is_set())
        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_download_via_download_event_success(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm
        expected_bytes = b"%PDF-1.4 dummy pdf content"
        response = MagicMock()
        response.url = "https://example.com/paper"
        response.status = 200
        response.headers = {"content-type": "application/pdf", "x-test": "present"}
        response.frame = mock_page.main_frame
        response.request.is_navigation_request.return_value = True
        handlers = {}
        mock_page.on.side_effect = lambda event, handler: handlers.update({event: handler})
        response_seen = asyncio.Event()

        with tempfile.TemporaryDirectory() as tmp_dir:
            temp_file = Path(tmp_dir) / "sample.pdf"
            temp_file.write_bytes(expected_bytes)
            mock_download = MagicMock()
            mock_download.path = AsyncMock(return_value=str(temp_file))

            async def download_event(*args, **kwargs):
                await response_seen.wait()
                return mock_download

            async def slow_goto(*args, **kwargs):
                handlers["response"](response)
                response_seen.set()
                await asyncio.sleep(10)

            mock_page.wait_for_event = AsyncMock(side_effect=download_event)
            mock_page.goto = AsyncMock(side_effect=slow_goto)
            result = await self.client.download("https://example.com/paper")

        self.assertEqual(result.url, response.url)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers, response.headers)
        self.assertEqual(result.content, expected_bytes)
        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_download_when_navigation_finishes_before_event(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm
        response = MagicMock()
        response.url = "https://example.com/final"
        response.status = 403
        response.headers = {"content-type": "text/plain", "x-test": "present"}
        response.frame = mock_page.main_frame
        response.request.is_navigation_request.return_value = True
        handlers = {}
        mock_page.on.side_effect = lambda event, handler: handlers.update({event: handler})

        with tempfile.TemporaryDirectory() as tmp_dir:
            temp_file = Path(tmp_dir) / "response.txt"
            temp_file.write_bytes(b"denied")
            mock_download = MagicMock()
            mock_download.path = AsyncMock(return_value=str(temp_file))

            async def delayed_download(*args, **kwargs):
                await asyncio.sleep(0.01)
                return mock_download

            async def goto_error(*args, **kwargs):
                handlers["response"](response)
                raise PlaywrightError("Page.goto: Download is starting")

            mock_page.wait_for_event = AsyncMock(side_effect=delayed_download)
            mock_page.goto = AsyncMock(side_effect=goto_error)
            result = await self.client.download("https://example.com/redirect")

        self.assertEqual(result.url, response.url)
        self.assertEqual(result.status_code, 403)
        self.assertEqual(result.headers, response.headers)
        self.assertEqual(result.content, b"denied")
        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_download_inline_pdf_and_http_error(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        for status, content_type, body in (
            (200, "application/pdf", b"%PDF-1.4 inline"),
            (429, "application/xml", b"Too many requests"),
        ):
            with self.subTest(status=status):
                mock_cm, mock_context, mock_page = self._create_mock_browser_env()
                mock_camoufox_cls.return_value = mock_cm
                response = MagicMock()
                response.url = "https://example.com/final"
                response.status = status
                response.headers = {"content-type": content_type}
                response.body = AsyncMock(return_value=body)
                mock_page.goto.return_value = response
                mock_page.wait_for_event = AsyncMock(side_effect=self._wait_forever)

                result = await self.client.download("https://example.com/paper")

                self.assertEqual(result.status_code, status)
                self.assertEqual(result.headers, response.headers)
                self.assertEqual(result.content, body)
                mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_download_validates_xml(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        for body, valid in (
            (b'<feed xmlns="http://www.w3.org/2005/Atom"/>', True),
            (b"<feed>", False),
            (b'<?xml version="1.0" encoding="not-a-real-encoding"?><feed/>', False),
        ):
            with self.subTest(valid=valid):
                mock_cm, mock_context, mock_page = self._create_mock_browser_env()
                mock_camoufox_cls.return_value = mock_cm
                response = MagicMock()
                response.url = "https://example.com/query"
                response.status = 200
                response.headers = {"Content-Type": "application/atom+xml; charset=utf-8"}
                response.body = AsyncMock(return_value=body)
                mock_page.goto.return_value = response
                mock_page.wait_for_event = AsyncMock(side_effect=self._wait_forever)

                if valid:
                    result = await self.client.download(response.url)
                    self.assertEqual(result.content, body)
                else:
                    with self.assertRaisesRegex(RequestClientError, "Invalid XML"):
                        await self.client.download(response.url)
                mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_download_event_validates_xml(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        for body, valid in (
            (b'<feed xmlns="http://www.w3.org/2005/Atom"/>', True),
            (b"<feed>", False),
        ):
            with self.subTest(valid=valid), tempfile.TemporaryDirectory() as tmp_dir:
                mock_cm, mock_context, mock_page = self._create_mock_browser_env()
                mock_camoufox_cls.return_value = mock_cm
                response = MagicMock()
                response.url = "https://example.com/query"
                response.status = 200
                response.headers = {"content-type": "application/atom+xml"}
                response.frame = mock_page.main_frame
                response.request.is_navigation_request.return_value = True
                handlers = {}
                mock_page.on.side_effect = lambda event, handler: handlers.update(
                    {event: handler}
                )
                temp_file = Path(tmp_dir) / "query"
                temp_file.write_bytes(body)
                mock_download = MagicMock()
                mock_download.path = AsyncMock(return_value=str(temp_file))

                async def goto_error(*args, **kwargs):
                    handlers["response"](response)
                    raise PlaywrightError("Page.goto: Download is starting")

                async def delayed_download(*args, **kwargs):
                    await asyncio.sleep(0.01)
                    return mock_download

                mock_page.goto = AsyncMock(side_effect=goto_error)
                mock_page.wait_for_event = AsyncMock(side_effect=delayed_download)
                if valid:
                    result = await self.client.download(response.url)
                    self.assertEqual(result.content, body)
                    self.assertEqual(result.headers, response.headers)
                else:
                    with self.assertRaisesRegex(RequestClientError, "Invalid XML"):
                        await self.client.download(response.url)
                mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_download_event_does_not_hide_navigation_failure(
        self,
        mock_camoufox_cls: MagicMock,
    ) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm

        mock_page.goto.side_effect = PlaywrightError(
            "Connection refused"
        )
        mock_page.wait_for_event.return_value = MagicMock()

        with self.assertRaisesRegex(
            RequestClientError,
            "Navigation failed: https://example.com",
        ):
            await self.client.download(
                "https://example.com"
            )

        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_inline_response_wins_over_download_event_timeout(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm
        response = MagicMock()
        response.url = "https://example.com/paper"
        response.status = 200
        response.headers = {"content-type": "application/pdf"}
        response.body = AsyncMock(return_value=b"%PDF-1.4")
        mock_page.goto.return_value = response
        mock_page.wait_for_event.side_effect = PlaywrightTimeoutError("timeout")

        result = await self.client.download(response.url)

        self.assertEqual(result.content, b"%PDF-1.4")
        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_download_navigation_failure_is_reported(
        self, mock_camoufox_cls: MagicMock
    ) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm
        mock_page.goto.side_effect = PlaywrightError("Connection refused")
        mock_page.wait_for_event = AsyncMock(side_effect=self._wait_forever)

        with self.assertRaisesRegex(RequestClientError, "Navigation failed: https://example.com"):
            await self.client.download("https://example.com")
        mock_context.close.assert_awaited_once()

    @patch(
        "research_agent_mcp.services.request.camoufox_request_client.AsyncCamoufox"
    )
    async def test_download_timeout_is_reported(
        self,
        mock_camoufox_cls: MagicMock,
    ) -> None:
        mock_cm, mock_context, mock_page = self._create_mock_browser_env()
        mock_camoufox_cls.return_value = mock_cm

        mock_page.goto.side_effect = PlaywrightError(
            "Page.goto: Download is starting"
        )

        mock_page.wait_for_event.side_effect = (
            PlaywrightTimeoutError("timeout")
        )

        with self.assertRaisesRegex(
            RequestClientError,
            "Download timed out: https://example.com",
        ):
            await self.client.download(
                "https://example.com"
            )

        mock_context.close.assert_awaited_once()
