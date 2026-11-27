# services/model_service.py

from research_agent.services.open_web_ui_service import OpenWebUIService


class ModelService(OpenWebUIService):
    def __init__(self):
        super().__init__()

    async def list_models(self) -> dict:
        return {"models": await self.get_request("/api/v1/models/all")}