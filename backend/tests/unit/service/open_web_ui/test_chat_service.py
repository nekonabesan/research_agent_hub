"""
make test TEST_PATH=tests/unit/service/open_web_ui/test_chat_service.py
"""
import pytest

from research_agent.services.open_web_ui.chat_service import ChatService


@pytest.mark.asyncio
async def test_health():

    service = ChatService(None)

    result = await service.health()

    assert result == {
        "message": "Chat endpoint"
    }