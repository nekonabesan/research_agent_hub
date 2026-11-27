"""
make test TEST_PATH=tests/unit/service/open_web_ui/test_model_service.py
"""
import pytest

from unittest.mock import AsyncMock

from research_agent.services.open_web_ui.model_service import ModelService
from research_agent.services.open_web_ui_service import OpenWebUIService


@pytest.mark.asyncio
async def test_list_models(monkeypatch: pytest.MonkeyPatch):
    # モデル一覧の取得結果をモック
    mock_get = AsyncMock(
        return_value=[
            {"id": "qwen3:latest"},
        ]
    )
    monkeypatch.setattr(OpenWebUIService, "get_request", mock_get)
    # OpenWebUIService の get_request をモックに置き換え
    service = ModelService()
    # モデル一覧を取得
    result = await service.list_models()
    # 取得したモデル一覧を確認
    assert result["models"][0]["id"] == "qwen3:latest"
    # モデル一覧の取得が1回だけ呼び出されたことを確認
    mock_get.assert_awaited_once_with("/api/v1/models/all")