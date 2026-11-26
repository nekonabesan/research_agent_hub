"""
make test TEST_PATH=tests/unit/service/open_web_ui/test_model_service.py
"""
from unittest.mock import AsyncMock

import pytest

from research_agent.services.open_web_ui.model_service import ModelService


@pytest.mark.asyncio
async def test_list_models():
    # モデル一覧を取得できることを確認
    openwebui = AsyncMock()
    # モデル一覧の取得結果をモック
    openwebui.list_models.return_value = {
        "data": [{"id": "qwen3:latest"}]
    }
    # モデル一覧を取得するサービスを作成
    service = ModelService(openwebui)
    # モデル一覧を取得
    result = await service.list_models()
    # 取得したモデル一覧を確認
    assert result["data"][0]["id"] == "qwen3:latest"
    # モデル一覧の取得が1回だけ呼び出されたことを確認
    openwebui.list_models.assert_awaited_once()