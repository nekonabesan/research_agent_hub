"""
make mcp-test-file tests/unit/service/request/test_fallback_request_client.py
"""

import unittest
from unittest.mock import AsyncMock

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.request.fallback_request_client import (
    FallbackRequestClient,
)
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)


class TestFallbackRequestClient(unittest.IsolatedAsyncioTestCase):
    def test_init_with_empty_clients_raises_value_error(self) -> None:
        """空のクライアントリストを渡した場合に ValueError が発生することを確認"""
        with self.assertRaises(ValueError):
            FallbackRequestClient(clients=[])

    def test_is_subclass_of_request_client(self) -> None:
        client_mock = AsyncMock(spec=RequestClient)
        fallback_client = FallbackRequestClient(clients=[client_mock])
        self.assertIsInstance(fallback_client, RequestClient)

    async def test_get_request_success_on_first_client(self) -> None:
        """1つ目のクライアントで GET が成功した場合、2つ目は呼ばれないことを確認"""
        client_1 = AsyncMock(spec=RequestClient)
        client_2 = AsyncMock(spec=RequestClient)
        client_1.get.return_value = RequestResponse(
            url="https://example.com",
            status_code=200, 
            headers={},
            content=b"OK"
        )

        fallback_client = FallbackRequestClient(clients=[client_1, client_2])
        response = await fallback_client.get(url="https://example.com")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"OK")
        client_1.get.assert_awaited_once_with(url="https://example.com")
        client_2.get.assert_not_awaited()

    async def test_get_request_fallback_to_second_client(self) -> None:
        """1つ目が RequestClientError で失敗した場合、2つ目にフォールバックして成功することを確認"""
        client_1 = AsyncMock(spec=RequestClient)
        client_2 = AsyncMock(spec=RequestClient)
        client_1.get.side_effect = RequestClientError("Connection timeout")
        client_2.get.return_value = RequestResponse(
            url="https://example.com",
            status_code=200, 
            headers={},
            content=b"Fallback OK"
        )

        fallback_client = FallbackRequestClient(clients=[client_1, client_2])
        response = await fallback_client.get(url="https://example.com")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"Fallback OK")
        client_1.get.assert_awaited_once_with(url="https://example.com")
        client_2.get.assert_awaited_once_with(url="https://example.com")

    async def test_get_request_all_clients_fail(self) -> None:
        """すべてのクライアントが失敗した場合、全エラー要約を含む RequestClientError を送出することを確認"""
        client_1 = AsyncMock(spec=RequestClient)
        client_2 = AsyncMock(spec=RequestClient)
        client_1.get.side_effect = RequestClientError("Error 1")
        client_2.get.side_effect = RequestClientError("Error 2")

        fallback_client = FallbackRequestClient(clients=[client_1, client_2])

        with self.assertRaises(RequestClientError) as ctx:
            await fallback_client.get(url="https://example.com")

        error_message = str(ctx.exception)
        self.assertIn("Error 1", error_message)
        self.assertIn("Error 2", error_message)

    async def test_get_request_unexpected_exception_not_caught(self) -> None:
        """RequestClientError 以外の予期しない例外（バグ等）はフォールバックせず即座に送出することを確認"""
        client_1 = AsyncMock(spec=RequestClient)
        client_2 = AsyncMock(spec=RequestClient)
        client_1.get.side_effect = TypeError("Unexpected bug")

        fallback_client = FallbackRequestClient(clients=[client_1, client_2])

        with self.assertRaises(TypeError):
            await fallback_client.get(url="https://example.com")

        client_2.get.assert_not_awaited()

    async def test_post_request_success_and_fallback(self) -> None:
        """POST リクエストでのフォールバック動作を確認"""
        client_1 = AsyncMock(spec=RequestClient)
        client_2 = AsyncMock(spec=RequestClient)
        client_1.post.side_effect = RequestClientError("403 Forbidden")
        client_2.post.return_value = RequestResponse(
            url="https://example.com",
            status_code=201, 
            headers={},
            content=b"Created"
        )

        fallback_client = FallbackRequestClient(clients=[client_1, client_2])
        payload = {"key": "value"}
        response = await fallback_client.post(url="https://example.com", data=payload)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.content, b"Created")
        client_1.post.assert_awaited_once_with(url="https://example.com", data=payload)
        client_2.post.assert_awaited_once_with(url="https://example.com", data=payload)

    async def test_download_request_success(self) -> None:
        """1つ目のクライアントで download が成功する正常系を確認"""
        client_mock = AsyncMock(spec=RequestClient)
        client_mock.download.return_value = RequestResponse(
            url="https://example.com",
            status_code=200, 
            headers={},
            content=b"Downloaded"
        )

        fallback_client = FallbackRequestClient(clients=[client_mock])
        response = await fallback_client.download(url="https://example.com")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"Downloaded")
        client_mock.download.assert_awaited_once_with(url="https://example.com")

    async def test_download_request_fallback_on_not_implemented_error(self) -> None:
        """download が NotImplementedError のクライアントをスキップして次のクライアントへフォールバックすることを確認"""
        client_1 = AsyncMock(spec=RequestClient)
        client_2 = AsyncMock(spec=RequestClient)
        client_1.download.side_effect = NotImplementedError("Not supported")
        client_2.download.return_value = RequestResponse(
            url="https://example.com",
            status_code=200, 
            headers={},
            content=b"Downloaded via Camoufox"
        )

        fallback_client = FallbackRequestClient(clients=[client_1, client_2])
        response = await fallback_client.download(url="https://example.com")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"Downloaded via Camoufox")
        client_1.download.assert_awaited_once_with(url="https://example.com")
        client_2.download.assert_awaited_once_with(url="https://example.com")

    async def test_request_method_fallback(self) -> None:
        """保護メソッド _request 経由でもフォールバックが機能することを確認"""
        client_1 = AsyncMock(spec=RequestClient)
        client_2 = AsyncMock(spec=RequestClient)
        client_1._request.side_effect = RequestClientError("Failed")
        client_2._request.return_value = RequestResponse(
            url="https://example.com",
            status_code=200, 
            headers={},
            content=b"Raw OK"
        )

        fallback_client = FallbackRequestClient(clients=[client_1, client_2])
        response = await fallback_client._request(
            method="GET", url="https://example.com", data=None
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"Raw OK")
        client_1._request.assert_awaited_once_with(
            method="GET", url="https://example.com", data=None
        )
        client_2._request.assert_awaited_once_with(
            method="GET", url="https://example.com", data=None
        )
