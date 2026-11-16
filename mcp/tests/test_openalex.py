import httpx
import pytest

from pathlib import Path

from research_agent_mcp.main import create_server
from research_agent_mcp.config.settings import Settings
from research_agent_mcp.services.openalex_service import (
    OpenAlexService,
)

@pytest.mark.asyncio
async def test_openalex_search() -> None:
    # OpenAlexサービスのインスタンスを作成
    service = OpenAlexService()
    # 検索クエリを指定して論文情報を取得
    results = await service.search(
        query="large language model",
        limit=5,
    )
    # 検索結果が正しく取得できていることを確認
    assert len(results) > 0
    # 最初の論文情報が正しく取得できていることを確認
    first = results[0]
    # タイトルが存在し、文字列であることを確認
    assert first.title
    assert isinstance(first.title, str)

@pytest.mark.asyncio
async def test_openalex_tool_registered(
    tmp_path: Path,
) -> None:
    # サーバーを作成し、登録されているツールを取得
    server = create_server(
        Settings(
            filesystem_root=tmp_path,
            filesystem_write_enabled=True,
        )
    )
    # OpenAlex検索ツールを取得
    tool = await server.get_tool(
        "openalex_search",
    )
    # OpenAlex検索ツールが正しく取得できていることを確認
    assert tool is not None