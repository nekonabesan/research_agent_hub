"""
make test TEST_PATH=tests/unit/service/test_open_web_ui_service.py
"""
import httpx
import json
import unittest
from unittest.mock import AsyncMock, patch

from research_agent.config.settings import settings
from research_agent.services.open_web_ui_service import OpenWebUIService


class TestOpenWebUIService(unittest.IsolatedAsyncioTestCase):
    async def test_get_request(self) -> None:
        expected = {"key": "value"}
        request = httpx.Request("GET", f"{settings.openwebui_url}/api/test")
        response = httpx.Response(200, json=expected, request=request)
        # 正常なレスポンスをモック
        with patch(
            "httpx.AsyncClient.request",
            new_callable=AsyncMock,
            return_value=response,
        ) as mock_request:
            service = OpenWebUIService()
            result = await service.get_request("/api/test")
            await service.close()
        # 呼び出し検証も request の引数に合わせる
        self.assertEqual(result, expected)
        mock_request.assert_awaited_once_with(
            method="GET",
            url="/api/test",
            params=None,
            json=None,
        )

    async def test_get_request_error(self) -> None:
        request = httpx.Request("GET", f"{settings.openwebui_url}/api/test")
        response = httpx.Response(404, request=request)
        # HTTPStatusError を発生させるために response.raise_for_status() が呼ばれることを期待
        with patch(
            "httpx.AsyncClient.request",
            new_callable=AsyncMock,
            return_value=response,
        ) as mock_request:
            service = OpenWebUIService()
            with self.assertRaises(httpx.HTTPStatusError):
                await service.get_request("/api/test")
            await service.close()
        # 呼び出し検証も request の引数に合わせる
        mock_request.assert_awaited_once_with(
            method="GET",
            url="/api/test",
            params=None,
            json=None,
        )

    async def test_post_request(self) -> None:
        expected = {"key": "value"}
        request = httpx.Request("POST", f"{settings.openwebui_url}/api/test")
        response = httpx.Response(200, json=expected, request=request)
        # 正常なレスポンスをモック
        with patch(
            "httpx.AsyncClient.request",
            new_callable=AsyncMock,
            return_value=response,
        ) as mock_request:
            service = OpenWebUIService()
            result = await service.post_request("/api/test", data={"key": "value"})
            await service.close()
        # 呼び出し検証も request の引数に合わせる
        self.assertEqual(result, expected)
        mock_request.assert_awaited_once_with(
            method="POST",
            url="/api/test",
            params=None,
            json={"key": "value"},
        )

    async def test_post_request_error(self) -> None:
        request = httpx.Request("POST", f"{settings.openwebui_url}/api/test")
        response = httpx.Response(404, request=request)
        # エラー時のレスポンスをモック
        with patch(
            "httpx.AsyncClient.request",
            new_callable=AsyncMock,
            return_value=response,
        ) as mock_request:
            service = OpenWebUIService()
            with self.assertRaises(httpx.HTTPStatusError):
                await service.post_request("/api/test", data={"key": "value"})
            await service.close()
        # 呼び出し検証も request の引数に合わせる
        mock_request.assert_awaited_once_with(
            method="POST",
            url="/api/test",
            params=None,
            json={"key": "value"},
        )

    async def test_post_request_invalid_json(self) -> None:
        request = httpx.Request("POST", f"{settings.openwebui_url}/api/test")
        response = httpx.Response(200, content="invalid json", request=request)
        # 無効な JSON のレスポンスをモック
        with patch(
            "httpx.AsyncClient.request",
            new_callable=AsyncMock,
            return_value=response,
        ) as mock_request:
            service = OpenWebUIService()
            with self.assertRaises(json.JSONDecodeError):
                await service.post_request("/api/test", data={"key": "value"})
            await service.close()
        # 呼び出し検証も request の引数に合わせる
        mock_request.assert_awaited_once_with(
            method="POST",
            url="/api/test",
            params=None,
            json={"key": "value"},
        )

    async def test_get_request_error(self) -> None:
        request = httpx.Request("GET", f"{settings.openwebui_url}/api/test")
        response = httpx.Response(404, request=request)
        # エラー時のレスポンスをモック
        with patch(
            "httpx.AsyncClient.request",
            new_callable=AsyncMock,
            return_value=response,
        ):
            service = OpenWebUIService()
            with self.assertRaises(httpx.HTTPStatusError):
                await service.get_request("/api/test")
            await service.close()

    async def test_get_request_invalid_json(self) -> None:
        request = httpx.Request("GET", f"{settings.openwebui_url}/api/test")
        response = httpx.Response(200, content=b"invalid json", request=request)
        # 無効な JSON のレスポンスをモック
        with patch(
            "httpx.AsyncClient.request",
            new_callable=AsyncMock,
            return_value=response,
        ) as mock_request:
            service = OpenWebUIService()
            with self.assertRaises(json.JSONDecodeError):
                await service.get_request("/api/test")
            await service.close()
        # 呼び出し検証も request の引数に合わせる
        mock_request.assert_awaited_once_with(
            method="GET",
            url="/api/test",
            params=None,
            json=None,
        )
