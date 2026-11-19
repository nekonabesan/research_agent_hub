import httpx
import pytest

from research_agent.config.settings import settings
from research_agent.main import app


@pytest.mark.asyncio
async def test_agent_can_search_and_answer() -> None:

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(
            app=app,
        ),
        base_url="http://test",
        headers={
            "User-Agent": (
                "Mozilla/5.0 "
                "(X11; Linux x86_64) "
                "AppleWebKit/537.36 "
                "(KHTML, like Gecko) "
                "Chrome/131.0 Safari/537.36"
            ),
            "Accept": "application/json",
        },
    ) as client:

        response = await client.post(
            "/v1/chat/completions",
            json={
                "model": settings.llm_model,
                "messages": [{"role": "user", "content": (
                    "FastMCPについて最新情報を検索して簡潔に要約してください"
                )}],
            },
        )

    assert response.status_code == 200

    payload = response.json()

    content = payload["choices"][0]["message"]["content"]
    assert content
    assert len(content) > 10