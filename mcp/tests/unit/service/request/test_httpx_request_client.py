"""
make mcp-test-file tests/unit/service/request/test_httpx_request_client.py
"""

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.request.httpx_request_client import (
    HttpxRequestClient,
)
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)


class TestHttpxRequestClient(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.client = HttpxRequestClient()

    def _create_mock_async_client(self) -> tuple[MagicMock, AsyncMock]:
        """httpx.AsyncClient のコンテキストマネージャとクライアントモックを生成"""
        mock_client = AsyncMock()
        mock_client.request = AsyncMock()

        mock_cm = MagicMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cm.__aexit__ = AsyncMock(return_value=None)

        return mock_cm, mock_client

    def test_is_subclass_of_request_client(self) -> None:
        self.assertIsInstance(self.client, RequestClient)

    @patch(
        "research_agent_mcp.services.request.httpx_request_client.httpx.AsyncClient"
    )
    async def test_get_request_success(self, mock_async_client_cls: MagicMock) -> None:
        mock_cm, mock_client = self._create_mock_async_client()
        mock_async_client_cls.return_value = mock_cm

        mock_response = MagicMock()
        mock_response.url = "https://example.com"
        mock_response.status_code = 200
        mock_response.headers = {"content-type": "text/html"}
        mock_response.content = b"<html>Example</html>"
        mock_client.request.return_value = mock_response

        response = await self.client.get(url="https://example.com")

        self.assertIsInstance(response, RequestResponse)
        self.assertEqual(response.url, "https://example.com")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers, {"content-type": "text/html"})
        self.assertEqual(response.content, b"<html>Example</html>")
        mock_client.request.assert_awaited_once_with(
            method="GET",
            url="https://example.com",
            json=None,
        )

    @patch(
        "research_agent_mcp.services.request.httpx_request_client.httpx.AsyncClient"
    )
    async def test_post_request_success(
        self, mock_async_client_cls: MagicMock
    ) -> None:
        mock_cm, mock_client = self._create_mock_async_client()
        mock_async_client_cls.return_value = mock_cm

        mock_response = MagicMock()
        mock_response.url = "https://example.comapi"
        mock_response.status_code = 201
        mock_response.headers = {"content-type": "application/json"}
        mock_response.content = b'{"status": "created"}'
        mock_client.request.return_value = mock_response

        payload = {"key": "value"}
        response = await self.client.post(url="https://example.comapi", data=payload)

        self.assertIsInstance(response, RequestResponse)
        self.assertEqual(response.url, "https://example.comapi")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.headers, {"content-type": "application/json"})
        self.assertEqual(response.content, b'{"status": "created"}')
        mock_client.request.assert_awaited_once_with(
            method="POST",
            url="https://example.comapi",
            json=payload,
        )

    @patch(
        "research_agent_mcp.services.request.httpx_request_client.httpx.AsyncClient"
    )
    async def test_download_request_success(
        self, mock_async_client_cls: MagicMock
    ) -> None:
        mock_cm, mock_client = self._create_mock_async_client()
        mock_async_client_cls.return_value = mock_cm

        mock_response = MagicMock()
        mock_response.url = "https://example.comfile.pdf"
        mock_response.status_code = 200
        mock_response.headers = {"content-type": "application/pdf"}
        mock_response.content = b"%PDF-1.4 binary"
        mock_client.request.return_value = mock_response

        response = await self.client.download(url="https://example.comfile.pdf")

        self.assertIsInstance(response, RequestResponse)
        self.assertEqual(response.url, "https://example.comfile.pdf")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"%PDF-1.4 binary")
        mock_client.request.assert_awaited_once_with(
            method="GET",
            url="https://example.comfile.pdf",
            json=None,
        )

    @patch(
        "research_agent_mcp.services.request.httpx_request_client.httpx.AsyncClient"
    )
    async def test_request_timeout_raises_request_client_error(
        self, mock_async_client_cls: MagicMock
    ) -> None:
        mock_cm, mock_client = self._create_mock_async_client()
        mock_async_client_cls.return_value = mock_cm
        mock_client.request.side_effect = httpx.ReadTimeout("Read timed out")

        with self.assertRaises(RequestClientError):
            await self.client.get(url="https://example.com")

    @patch(
        "research_agent_mcp.services.request.httpx_request_client.httpx.AsyncClient"
    )
    async def test_request_network_error_raises_request_client_error(
        self, mock_async_client_cls: MagicMock
    ) -> None:
        mock_cm, mock_client = self._create_mock_async_client()
        mock_async_client_cls.return_value = mock_cm
        mock_client.request.side_effect = httpx.ConnectError("Connection failed")

        with self.assertRaises(RequestClientError):
            await self.client.post(
                url="https://example.com", data={"key": "value"}
            )
