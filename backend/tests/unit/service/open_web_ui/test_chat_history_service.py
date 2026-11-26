"""
make test TEST_PATH=tests/unit/service/open_web_ui/test_chat_history_service.py
"""
from unittest.mock import AsyncMock

import pytest

from research_agent.services.open_web_ui.chat_history_service import ChatHistoryService


@pytest.mark.asyncio
async def test_get_chat():

    openwebui = AsyncMock()

    openwebui.get_chat.return_value = {
        "id": "chat-001"
    }

    service = ChatHistoryService(openwebui)

    result = await service.get_chat("chat-001")

    assert result["id"] == "chat-001"

    openwebui.get_chat.assert_awaited_once_with(
        "chat-001"
    )