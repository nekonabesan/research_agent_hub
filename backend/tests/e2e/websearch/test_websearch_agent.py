import httpx
import pytest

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
            "/chat",
            json={
                "message": (
                    "FastMCPについて最新情報を検索して"
                    "簡潔に要約してください"
                )
            },
        )

    assert response.status_code == 200

    payload = response.json()

    assert "response" in payload

    assert payload["response"]

    assert len(payload["response"]) > 10