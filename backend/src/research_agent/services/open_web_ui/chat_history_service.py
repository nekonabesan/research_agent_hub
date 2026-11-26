# services/chat_history_service.py

from research_agent.services.open_web_ui_service import OpenWebUIService


class ChatHistoryService:
    def __init__(self, openwebui_service: OpenWebUIService):
        self._openwebui_service = openwebui_service

    async def get_chat(self, chat_id: str) -> dict:
        return await self._openwebui_service.get_chat(chat_id)