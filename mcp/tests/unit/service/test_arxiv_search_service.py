"""
make mcp-test-file tests/unit/service/test_arxiv_search_service.py
"""
import asyncio
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from research_agent_mcp.models.arxiv import (
    ArxivError,
    ArxivTimeoutError,
)
from research_agent_mcp.models.openalex import (
    OpenAlexWork,
)
from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.arxiv_search_service import (
    ArxivSearchService,
)
from research_agent_mcp.services.request.request_client import RequestClientError


@pytest.fixture(autouse=True)
def reset_arxiv_rate_limit():
    """各テストの前後でクラス共通のレート制限状態をリセットする"""
    ArxivSearchService._last_request_time = 0.0
    ArxivSearchService._rate_lock = asyncio.Lock()
    yield
    ArxivSearchService._last_request_time = 0.0


@pytest.mark.parametrize("status", [302, 429, 500])
@pytest.mark.asyncio
async def test_search_http_error(status: int):
    service = ArxivSearchService()
    response = RequestResponse(
        url="https://export.arxiv.org/api/query",
        status_code=status,
        headers={},
        content=b"",
    )

    with (
        patch.object(
            service.request_client,
            "download",
            new_callable=AsyncMock,
            return_value=response,
        ),
        # テスト中に35秒待たされないよう sleep をモック化
        patch(
            "research_agent_mcp.services.arxiv_search_service.asyncio.sleep",
            new_callable=AsyncMock,
        ),
    ):
        with pytest.raises(
            ArxivError,
            match=f"HTTP {status}",
        ):
            await service.search(
                query="robotics",
                category="ti",
            )


@pytest.mark.asyncio
async def test_search_returns_openalex_work():

    service = ArxivSearchService()

    feed = type(
        "Feed",
        (),
        {
            "entries": [
                type(
                    "Entry",
                    (),
                    {
                        "id": "http://arxiv.org/abs/2501.12345",
                        "title": "Test Paper",
                        "summary": "Abstract",
                        "published": "2025-01-01",
                        "updated": "2025-01-01",
                        "links": [
                            type(
                                "Link",
                                (),
                                {
                                    "title": "pdf",
                                    "href": "http://arxiv.org/pdf/test.pdf",
                                },
                            )
                        ],
                    },
                )
            ]
        },
    )

    response = RequestResponse(
        url="https://export.arxiv.org/api/query",
        status_code=200,
        headers={"content-type": "application/atom+xml"},
        content=b"<feed/>",
    )
    with patch.object(
        service.request_client,
        "download",
        new_callable=AsyncMock,
        return_value=response,
    ) as download:

        with patch(
            "research_agent_mcp.services.arxiv_search_service.feedparser.parse",
            return_value=feed,
        ):

            results = await service.search(
                query='OpenVLA & RT-2" OR au:Kim',
                category="all",
                id_list=["2406.09246", "2307.15818"],
                start=3,
                max_results=7,
            )

    download.assert_awaited_once()
    request_url = download.await_args.args[0]
    assert urlsplit(request_url).path == "/api/query"
    assert parse_qs(urlsplit(request_url).query, keep_blank_values=True) == {
        "search_query": ['all:OpenVLA & RT-2" OR au:Kim'],
        "id_list": ["2406.09246,2307.15818"],
        "start": ["3"],
        "max_results": ["7"],
    }

    assert len(results) == 1

    assert isinstance(
        results[0],
        OpenAlexWork,
    )

    assert (
        results[0].title
        == "Test Paper"
    )


@pytest.mark.asyncio
async def test_search_timeout():

    service = ArxivSearchService()
    error = RequestClientError("download failed")
    error.__cause__ = PlaywrightTimeoutError("timeout")

    with patch.object(
        service.request_client,
        "download",
        new_callable=AsyncMock,
        side_effect=error,
    ):

        with pytest.raises(
            ArxivTimeoutError,
        ):
            await service.search(
                query="robotics",
                category="ti",
            )


@pytest.mark.asyncio
async def test_search_download_failure():
    service = ArxivSearchService()
    with patch.object(
        service.request_client,
        "download",
        new_callable=AsyncMock,
        side_effect=RequestClientError("invalid XML"),
    ):
        with pytest.raises(ArxivError, match="arXiv search failed"):
            await service.search(
                query="robotics",
                category="ti",
            )

@pytest.mark.asyncio
async def test_search_unexpected_error():

    service = ArxivSearchService()

    with patch.object(
        service.request_client,
        "download",
        new_callable=AsyncMock,
        side_effect=RuntimeError("unexpected"),
    ):

        with pytest.raises(
            ArxivError,
        ):
            await service.search(
                query="robotics",
                category="ti",
            )


@pytest.mark.asyncio
async def test_search_timeout_cancels_request():
    service = ArxivSearchService(timeout_seconds=0.01)
    cancelled = asyncio.Event()

    async def wait_for_download(_url: str):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    with patch.object(
        service.request_client,
        "download",
        new_callable=AsyncMock,
        side_effect=wait_for_download,
    ):
        with pytest.raises(ArxivTimeoutError):
            await service.search(
                query="robotics",
                category="ti",
            )
    assert cancelled.is_set()


@pytest.mark.asyncio
async def test_search_returns_empty_feed():
    service = ArxivSearchService()
    response = RequestResponse(
        url="https://export.arxiv.org/api/query",
        status_code=200,
        headers={"content-type": "application/atom+xml"},
        content=b'<feed xmlns="http://www.w3.org/2005/Atom"/>',
    )
    with patch.object(
        service.request_client,
        "download",
        new_callable=AsyncMock,
        return_value=response,
    ) as download:
        assert await service.search(
            query="robotics",
            category="ti",
        ) == []
    request_url = download.await_args.args[0]
    assert parse_qs(urlsplit(request_url).query, keep_blank_values=True)["id_list"] == [""]