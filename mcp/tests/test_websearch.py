import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field

import httpx
import pytest
from fastmcp import Client, FastMCP

from research_agent_mcp.config.settings import Settings
from research_agent_mcp.main import create_search_provider
from research_agent_mcp.models.websearch import (
    MAX_SEARCH_RESULTS,
    WebSearchResponse,
)
from research_agent_mcp.services.search_provider import (
    SearchProviderError,
    SearchRateLimitError,
    SearchResultItem,
    SearXNGSearchProvider,
)
from research_agent_mcp.services.websearch_service import WebSearchService
from research_agent_mcp.tools.websearch import register_websearch_tools


@dataclass
class StubSearchProvider:
    """外部通信を行わず、検索サービスの分岐を検証するテストプロバイダ。"""

    results: Sequence[SearchResultItem] = ()
    error: Exception | None = None
    delay_seconds: float = 0
    calls: list[tuple[str, int, str]] = field(default_factory=list)

    async def search(
        self,
        query: str,
        max_results: int,
        region: str,
    ) -> Sequence[SearchResultItem]:
        self.calls.append((query, max_results, region))
        if self.delay_seconds:
            await asyncio.sleep(self.delay_seconds)
        if self.error is not None:
            raise self.error
        return self.results


@pytest.mark.asyncio
async def test_search_returns_bounded_structured_results() -> None:
    provider = StubSearchProvider(
        results=[
            SearchResultItem(
                title="<b>Useful title</b>",
                url="https://example.com/article",
                snippet=f"<p>{'x' * 600}</p>",
            )
            for _ in range(MAX_SEARCH_RESULTS + 2)
        ]
    )
    service = WebSearchService(provider)

    response = await service.search("  research topic  ", max_results=MAX_SEARCH_RESULTS)

    assert isinstance(response, WebSearchResponse)
    assert response.status == "success"
    assert response.query == "research topic"
    assert len(response.results) == MAX_SEARCH_RESULTS
    assert response.results[0].title == "Useful title"
    assert len(response.results[0].snippet) == 400
    assert provider.calls == [("research topic", MAX_SEARCH_RESULTS, "us-en")]


@pytest.mark.asyncio
async def test_invalid_query_and_result_limit_return_structured_errors() -> None:
    provider = StubSearchProvider()
    service = WebSearchService(provider)

    empty_query = await service.search("   ")
    too_many_results = await service.search("topic", max_results=MAX_SEARCH_RESULTS + 1)

    assert empty_query.status == "error"
    assert empty_query.error is not None
    assert empty_query.error.code == "invalid_request"
    assert too_many_results.status == "error"
    assert too_many_results.error is not None
    assert too_many_results.error.code == "invalid_request"
    assert provider.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider_error", "expected_code"),
    [
        (SearchRateLimitError("private provider details"), "rate_limited"),
        (SearchProviderError("private provider details"), "provider_error"),
    ],
)
async def test_provider_errors_are_safe_structured_responses(
    provider_error: Exception,
    expected_code: str,
) -> None:
    service = WebSearchService(StubSearchProvider(error=provider_error))

    response = await service.search("topic")

    assert response.status == "error"
    assert response.error is not None
    assert response.error.code == expected_code
    assert response.error.retryable
    assert "private provider details" not in response.error.message


@pytest.mark.asyncio
async def test_search_timeout_returns_structured_error() -> None:
    service = WebSearchService(
        StubSearchProvider(delay_seconds=0.1),
        timeout_seconds=0.01,
    )

    response = await service.search("topic")

    assert response.status == "error"
    assert response.error is not None
    assert response.error.code == "timeout"
    assert response.error.retryable


@pytest.mark.asyncio
async def test_invalid_result_urls_are_excluded() -> None:
    service = WebSearchService(
        StubSearchProvider(
            results=[
                SearchResultItem(
                    title="Unsafe URL",
                    url="javascript:alert(1)",
                    snippet="not a valid citation",
                ),
                SearchResultItem(
                    title="Valid URL",
                    url="https://example.com",
                    snippet="valid",
                ),
            ]
        )
    )

    response = await service.search("topic")

    assert response.status == "success"
    assert [result.title for result in response.results] == ["Valid URL"]


@pytest.mark.asyncio
async def test_fastmcp_exposes_structured_websearch_response() -> None:
    service = WebSearchService(
        StubSearchProvider(
            error=SearchRateLimitError("sensitive provider message"),
        )
    )
    server = FastMCP("test-websearch")
    register_websearch_tools(server, service)

    async with Client(server) as client:
        tool = next(tool for tool in await client.list_tools() if tool.name == "websearch")
        result = await client.call_tool("websearch", {"query": "topic"})

    assert tool.input_schema["properties"]["max_results"]["maximum"] == MAX_SEARCH_RESULTS
    assert result.structured_content is not None
    assert result.structured_content["status"] == "error"
    assert result.structured_content["error"]["code"] == "rate_limited"


@pytest.mark.asyncio
async def test_fastmcp_invalid_arguments_are_protocol_errors() -> None:
    provider = StubSearchProvider()
    server = FastMCP("test-websearch-invalid")
    register_websearch_tools(server, WebSearchService(provider))

    async with Client(server) as client:
        result = await client.call_tool("websearch", {"query": ""}, raise_on_error=False)

    # FastMCPの入力検証はサービス実行より前なので、通常の構造化検索エラーとは異なる。
    assert result.is_error
    assert result.structured_content is None
    assert provider.calls == []


@pytest.mark.asyncio
async def test_fastmcp_empty_search_results_are_success() -> None:
    server = FastMCP("test-websearch-empty")
    register_websearch_tools(server, WebSearchService(StubSearchProvider()))

    async with Client(server) as client:
        result = await client.call_tool("websearch", {"query": "topic"})

    assert result.structured_content is not None
    assert result.structured_content["status"] == "success"
    assert result.structured_content["results"] == []


@pytest.mark.asyncio
async def test_fastmcp_serializes_success_response_as_json() -> None:
    service = WebSearchService(
        StubSearchProvider(
            results=[
                SearchResultItem(
                    title="Source",
                    url="https://example.com/source",
                    snippet="Short summary",
                )
            ]
        )
    )
    server = FastMCP("test-websearch-success")
    register_websearch_tools(server, service)

    async with Client(server) as client:
        result = await client.call_tool("websearch", {"query": "topic"})

    assert result.structured_content is not None
    assert result.structured_content["status"] == "success"
    assert result.structured_content["results"][0]["title"] == "Source"
    assert result.structured_content["results"][0]["url"] == "https://example.com/source"


@pytest.mark.asyncio
async def test_searxng_provider_parses_json_and_passes_language() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/search"
        assert request.url.params["format"] == "json"
        assert request.url.params["language"] == "ja"
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Local result",
                        "url": "https://example.com/local",
                        "content": "A local SearXNG result",
                    }
                ]
            },
        )

    provider = SearXNGSearchProvider(
        "http://searxng:8080",
        transport=httpx.MockTransport(handler),
    )

    results = await provider.search("topic", max_results=3, region="jp-ja")

    assert results == [
        SearchResultItem(
            title="Local result",
            url="https://example.com/local",
            snippet="A local SearXNG result",
        )
    ]


@pytest.mark.asyncio
async def test_searxng_rate_limit_is_classified() -> None:
    provider = SearXNGSearchProvider(
        "http://searxng:8080",
        transport=httpx.MockTransport(
            lambda request: httpx.Response(httpx.codes.TOO_MANY_REQUESTS)
        ),
    )

    with pytest.raises(SearchRateLimitError):
        await provider.search("topic", max_results=3, region="us-en")


def test_search_provider_is_selected_from_settings() -> None:
    provider = create_search_provider(
        Settings(
            websearch_provider="searxng",
            searxng_base_url="http://searxng:8080",
        )
    )

    assert isinstance(provider, SearXNGSearchProvider)


def test_searxng_selection_requires_base_url() -> None:
    with pytest.raises(ValueError, match="MCP_SEARXNG_BASE_URL"):
        create_search_provider(Settings(websearch_provider="searxng"))
