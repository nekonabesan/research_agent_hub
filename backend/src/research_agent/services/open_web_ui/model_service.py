# services/model_service.py

from research_agent.services.open_web_ui_service import OpenWebUIService


class ModelService:
    def __init__(self, openwebui_service: OpenWebUIService):
        self._openwebui_service = openwebui_service

    async def list_models(self) -> dict:
        return await self._openwebui_service.list_models()