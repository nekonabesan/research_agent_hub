from research_agent.services.open_web_ui_service import OpenWebUIService


class ChatService:
    def __init__(self, openwebui_service: OpenWebUIService):
        self._openwebui_service = openwebui_service

    async def health(self) -> dict:
        return {
            "message": "Chat endpoint"
        }