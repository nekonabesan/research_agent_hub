import httpx
import logging

from research_agent.config.settings import settings

logger = logging.getLogger(__name__)

class OpenWebUIService:

    def __init__(self) -> None:
        self._base_url = settings.openwebui_url
        self._api_key = settings.openwebui_api_key

    async def list_models(self) -> dict:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self._base_url}/api/models",
                timeout=30.0,
                headers = {
                    "Authorization": f"Bearer {self._api_key}",
                }
            )
            response.raise_for_status()
            return response.json()

    async def get_chat(
        self,
        chat_id: str,
    ) -> dict:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self._base_url}/api/v1/chats/{chat_id}",
                timeout=30.0,
                headers = {
                    "Authorization": f"Bearer {self._api_key}",
                }
            )
            response.raise_for_status()
            return response.json()