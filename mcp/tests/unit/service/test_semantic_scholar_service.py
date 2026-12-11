"""
make mcp-test-file tests/unit/service/test_semantic_scholar_service.py
"""
import asyncio
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest

from research_agent_mcp.models.openalex import OpenAlexWork
from research_agent_mcp.models.semantic_scholar import (
    SemanticScholarError,
    SemanticScholarTimeoutError,
)
from research_agent_mcp.services.request.request_client import RequestClientError
from research_agent_mcp.services.semantic_scholar_service import (
    RateLimiter,
    SemanticScholarService,
)


@dataclass
class DummyResponse:
    status_code: int
    content: bytes


class DummyRequestClient:
    """テスト用の RequestClient モック"""

    def __init__(self, responses: list[DummyResponse | Exception]) -> None:
        self._responses = list(responses)
        self.called_urls: list[str] = []
        self.called_headers: list[dict[str, str] | None] = []

    async def download(
        self,
        url: str,
        headers: dict[str, str] | None = None,
    ) -> DummyResponse:
        self.called_urls.append(url)
        self.called_headers.append(headers)
        if not self._responses:
            raise AssertionError("Unexpected extra download call")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def fast_rate_limiter(monkeypatch: pytest.MonkeyPatch) -> None:
    """テスト実行時に RateLimiter.wait() の待機をスキップする"""

    async def noop_wait(self: RateLimiter) -> None:
        return None

    monkeypatch.setattr(RateLimiter, "wait", noop_wait)


@pytest.mark.asyncio
async def test_rate_limiter_enforces_min_interval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """連続呼び出し時に min_interval に満たない差分だけ sleep することを検証"""
    sleep_calls: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleep_calls.append(seconds)

    monkeypatch.setattr(
        "research_agent_mcp.services.semantic_scholar_service.asyncio.sleep",
        fake_sleep,
    )

    limiter = RateLimiter(min_interval=1.05)
    # 1回目: 初回は _last_call == 0.0 のため待機なし
    await limiter.wait()
    assert len(sleep_calls) == 0

    # 2回目: 直前に呼ばれた状態（経過 0.05秒相当）を再現 -> 約1.0秒待機するはず
    import time

    limiter._last_call = time.monotonic() - 0.05
    await limiter.wait()

    assert len(sleep_calls) == 1
    assert 0.90 <= sleep_calls[0] <= 1.05


@pytest.mark.asyncio
async def test_search_success_and_mapping(
    fast_rate_limiter: None,
) -> None:
    """正常系: APIレスポンスが OpenAlexWork に正しくマッピングされること"""
    api_payload: dict[str, Any] = {
        "total": 2,
        "offset": 0,
        "data": [
            {
                "paperId": "abc12345",
                "title": "Vision-Language-Action Models",
                "year": 2024,
                "authors": [{"authorId": "1", "name": "Alice"}],
                "citationCount": 42,
                "influentialCitationCount": 5,
                "tldr": {"model": "tldr@v2", "text": "A survey on VLA."},
                "abstract": "Full abstract text.",
                "url": "https://semanticscholar.org",
                "openAccessPdf": {
                    "url": "https://example.com",
                    "status": "GREEN",
                },
                "externalIds": {
                    "ArXiv": "2406.09246",
                    "DOI": "10.1234/vla.2024",
                },
            },
            {
                # openAccessPdf と abstract が None のケース
                # -> ArXiv PDF へのフォールバックと TLDR 補完を確認
                "paperId": "def67890",
                "title": "Fallback Paper",
                "year": 2025,
                "authors": [],
                "citationCount": 10,
                "tldr": {"model": "tldr@v2", "text": "Short TLDR summary."},
                "abstract": None,
                "url": None,
                "openAccessPdf": None,
                "externalIds": {
                    "ArXiv": "2501.00001",
                    "DOI": None,
                },
            },
        ],
    }

    client = DummyRequestClient(
        [DummyResponse(status_code=200, content=json.dumps(api_payload).encode("utf-8"))]
    )
    service = SemanticScholarService(request_client=client)

    results = await service.search(
        query="OpenVLA",
        category="cs",
        start_date="20240101",
        end_date="20251231",
        start=5,
        max_results=2,
    )

    assert len(results) == 2
    assert all(isinstance(w, OpenAlexWork) for w in results)

    # 1件目の検証
    w1 = results[0]
    assert w1.openalex_id == "s2:abc12345"
    assert w1.title == "Vision-Language-Action Models"
    assert w1.year == 2024
    assert w1.cited_by_count == 42
    assert w1.abstract == "Full abstract text."
    assert w1.pdf_url == "https://example.com"
    assert w1.is_oa is True
    assert w1.has_fulltext is True
    assert w1.doi is not None and "10.1234/vla.2024" in w1.doi

    # 2件目の検証（arXivフォールバックとTLDR補完）
    w2 = results[1]
    assert w2.openalex_id == "s2:def67890"
    assert w2.abstract == "[TLDR] Short TLDR summary."
    assert w2.pdf_url == "https://arxiv.org/pdf/2501.00001.pdf"
    assert w2.oa_url == "https://arxiv.org/pdf/2501.00001.pdf"
    assert w2.is_oa is True

    # リクエストURLのクエリパラメータ検証
    assert len(client.called_urls) == 1
    parsed = urlparse(client.called_urls[0])
    qs = parse_qs(parsed.query)
    assert qs["query"] == ["OpenVLA"]
    assert qs["offset"] == ["5"]
    assert qs["limit"] == ["2"]
    assert qs["year"] == ["2024-2025"]


@pytest.mark.asyncio
async def test_search_retries_on_429_and_succeeds(
    fast_rate_limiter: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """HTTP 429 / 503 発生時にバックオフ待機してリトライし、最終的に成功すること"""
    backoff_sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        backoff_sleeps.append(seconds)

    monkeypatch.setattr(
        "research_agent_mcp.services.semantic_scholar_service.asyncio.sleep",
        fake_sleep,
    )

    payload = {"data": [{"paperId": "p1", "title": "Recovered Paper"}]}
    client = DummyRequestClient(
        [
            DummyResponse(status_code=429, content=b"Too Many Requests"),
            DummyResponse(status_code=503, content=b"Service Unavailable"),
            DummyResponse(status_code=200, content=json.dumps(payload).encode("utf-8")),
        ]
    )
    service = SemanticScholarService(request_client=client)

    results = await service.search(
        query="robotics",
        category="cs"
    )

    assert len(results) == 1
    assert results[0].title == "Recovered Paper"
    assert len(client.called_urls) == 3
    assert backoff_sleeps == [2.0, 4.0]


@pytest.mark.asyncio
async def test_search_raises_error_after_max_retries(
    fast_rate_limiter: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """429 がリトライ上限まで続いた場合に SemanticScholarError を送出すること"""

    async def fake_sleep(seconds: float) -> None:
        pass

    monkeypatch.setattr(
        "research_agent_mcp.services.semantic_scholar_service.asyncio.sleep",
        fake_sleep,
    )

    client = DummyRequestClient(
        [DummyResponse(status_code=429, content=b"Rate limited") for _ in range(4)]
    )
    service = SemanticScholarService(request_client=client)

    with pytest.raises(SemanticScholarError, match="HTTP 429"):
        await service.search(
            query="robotics",
            category="cs"
        )

    assert len(client.called_urls) == 4


@pytest.mark.asyncio
async def test_search_raises_error_on_http_400(
    fast_rate_limiter: None,
) -> None:
    """リトライ対象外のHTTPエラー (400) では即座に SemanticScholarError を送出すること"""
    client = DummyRequestClient(
        [DummyResponse(status_code=400, content=b"Bad Request")]
    )
    service = SemanticScholarService(request_client=client)

    with pytest.raises(SemanticScholarError, match="HTTP 400"):
        await service.search(
            query="",
            category=""
        )
        

    assert len(client.called_urls) == 1


@pytest.mark.asyncio
async def test_search_timeout_raises_semantic_scholar_timeout_error(
    fast_rate_limiter: None,
) -> None:
    """タイムアウト発生時に SemanticScholarTimeoutError へ変換されること"""
    client = DummyRequestClient([TimeoutError("request timed out")])
    service = SemanticScholarService(timeout_seconds=1.0, request_client=client)

    with pytest.raises(SemanticScholarTimeoutError):
        await service.search(
            query="slow query",
            category="cs"
        )


@pytest.mark.asyncio
async def test_search_wrapped_request_client_timeout_raises_timeout_error(
    fast_rate_limiter: None,
) -> None:
    """RequestClientError の __cause__ が TimeoutError の場合も SemanticScholarTimeoutError になること"""
    wrapped = RequestClientError("client error")
    wrapped.__cause__ = asyncio.TimeoutError("inner timeout")

    client = DummyRequestClient([wrapped])
    service = SemanticScholarService(request_client=client)

    with pytest.raises(SemanticScholarTimeoutError):
        await service.search(
            query="wrapped timeout",
            category="cs"
        )


@pytest.mark.asyncio
async def test_search_sends_api_key_header_when_configured(
    fast_rate_limiter: None,
) -> None:
    """api_key が設定されている場合、x-api-key ヘッダ付きでリクエストすること"""
    payload = {"data": []}
    client = DummyRequestClient(
        [DummyResponse(status_code=200, content=json.dumps(payload).encode("utf-8"))]
    )
    service = SemanticScholarService(request_client=client)
    service.api_key = "test-secret-api-key"

    await service.search(
        query="transformers",
        category="cs"
    )

    assert client.called_headers[0] == {"x-api-key": "test-secret-api-key"}
