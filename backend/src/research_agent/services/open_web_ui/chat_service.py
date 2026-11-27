from research_agent.services.open_web_ui_service import OpenWebUIService


class ChatService(OpenWebUIService):
    def __init__(
        self, 
    ):
        super().__init__()

    async def health(self) -> dict:
        return {
            "message": "Chat endpoint"
        }

    async def get_list_chats(self) -> dict:
        return {
            "chats": await super().get_request("/api/v1/chats/")
        }

    async def get_chats(
        self, 
        chat_id: str
    ) -> dict:
        return await super().get_request(f"/api/v1/chats/{chat_id}")