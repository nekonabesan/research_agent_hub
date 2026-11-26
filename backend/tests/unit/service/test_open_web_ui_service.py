"""
make test TEST_PATH=tests/unit/service/test_open_web_ui_service.py
"""
import asyncio
import httpx
import json
import unittest
from collections.abc import Awaitable, Callable
from unittest.mock import AsyncMock, patch

from research_agent.config.settings import settings
from research_agent.services.open_web_ui_service import OpenWebUIService


class TestOpenWebUIService(unittest.IsolatedAsyncioTestCase):
    async def test_list_models(self) -> None:
        expected = [{"id": "model-1"}]
        request = httpx.Request("GET", f"{settings.openwebui_url}/api/models")
        response = httpx.Response(200, json=expected, request=request)

        with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=response) as mock_get:
            result = await OpenWebUIService().list_models()

        self.assertEqual(result, expected)
        mock_get.assert_awaited_once_with(f"{settings.openwebui_url}/api/models")

    async def test_get_chat(self) -> None:
        chat_id = "chat-1"
        expected = {"id": chat_id}
        request = httpx.Request("GET", f"{settings.openwebui_url}/api/v1/chats/{chat_id}")
        response = httpx.Response(200, json=expected, request=request)

        with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=response) as mock_get:
            result = await OpenWebUIService().get_chat(chat_id)

        self.assertEqual(result, expected)
        mock_get.assert_awaited_once_with(f"{settings.openwebui_url}/api/v1/chats/{chat_id}")