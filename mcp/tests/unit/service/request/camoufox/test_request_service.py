"""
make mcp-test-file tests/unit/service/request/camoufox/test_request_service.py
"""
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.request.camoufox.request_service import (
    CamoufoxRequestClient,
)
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)


@pytest.fixture
def client() -> CamoufoxRequestClient:
    return CamoufoxRequestClient()


@pytest.fixture
def browser_env() -> tuple[MagicMock, AsyncMock, MagicMock]:
    mock_page = MagicMock()
    mock_page.goto = AsyncMock()
    mock_page.request.post = AsyncMock()

    mock_context = AsyncMock()
    mock_context.new_page = AsyncMock(
        return_value=mock_page,
    )
    mock_context.close = AsyncMock()

    mock_browser = MagicMock()
    mock_browser.new_context = AsyncMock(
        return_value=mock_context,
    )

    mock_cm = MagicMock()
    mock_cm.__aenter__ = AsyncMock(
        return_value=mock_browser,
    )
    mock_cm.__aexit__ = AsyncMock(
        return_value=None,
    )

    return (
        mock_cm,
        mock_context,
        mock_page,
    )


def test_is_subclass_of_request_client(
    client: CamoufoxRequestClient,
) -> None:
    assert isinstance(
        client,
        RequestClient,
    )


@patch(
    "research_agent_mcp.services.request.camoufox.request_service.AsyncCamoufox"
)
@pytest.mark.asyncio
async def test_get_success(
    mock_camoufox_cls: MagicMock,
    client: CamoufoxRequestClient,
    browser_env: tuple[MagicMock, AsyncMock, MagicMock],
) -> None:
    mock_cm, mock_context, mock_page = browser_env
    mock_camoufox_cls.return_value = mock_cm

    response = MagicMock()
    response.url = "https://example.com"
    response.status = 200
    response.headers = {
        "content-type": "text/html",
    }
    response.body = AsyncMock(
        return_value=b"<html>Hello</html>",
    )

    mock_page.goto.return_value = response

    result = await client.get(
        "https://example.com"
    )

    assert isinstance(
        result,
        RequestResponse,
    )
    assert result.url == "https://example.com"
    assert result.status_code == 200
    assert result.headers == response.headers
    assert result.content == b"<html>Hello</html>"

    mock_page.goto.assert_awaited_once_with(
        "https://example.com",
        wait_until="networkidle",
        timeout=30000,
    )

    mock_context.close.assert_awaited_once()


@patch(
    "research_agent_mcp.services.request.camoufox.request_service.AsyncCamoufox"
)
@pytest.mark.asyncio
async def test_get_no_response(
    mock_camoufox_cls: MagicMock,
    client: CamoufoxRequestClient,
    browser_env: tuple[MagicMock, AsyncMock, MagicMock],
) -> None:
    mock_cm, mock_context, mock_page = browser_env
    mock_camoufox_cls.return_value = mock_cm

    mock_page.goto.return_value = None

    with pytest.raises(
        RequestClientError,
        match="No response received",
    ):
        await client.get(
            "https://example.com"
        )

    mock_context.close.assert_awaited_once()


@patch(
    "research_agent_mcp.services.request.camoufox.request_service.AsyncCamoufox"
)
@pytest.mark.asyncio
async def test_get_timeout(
    mock_camoufox_cls: MagicMock,
    client: CamoufoxRequestClient,
    browser_env: tuple[MagicMock, AsyncMock, MagicMock],
) -> None:
    mock_cm, mock_context, mock_page = browser_env
    mock_camoufox_cls.return_value = mock_cm

    mock_page.goto.side_effect = (
        PlaywrightTimeoutError(
            "Timeout exceeded"
        )
    )

    with pytest.raises(
        RequestClientError,
        match="Request timed out",
    ):
        await client.get(
            "https://example.com"
        )

    mock_context.close.assert_awaited_once()


@patch(
    "research_agent_mcp.services.request.camoufox.request_service.AsyncCamoufox"
)
@pytest.mark.asyncio
async def test_get_playwright_error(
    mock_camoufox_cls: MagicMock,
    client: CamoufoxRequestClient,
    browser_env: tuple[MagicMock, AsyncMock, MagicMock],
) -> None:
    mock_cm, mock_context, mock_page = browser_env
    mock_camoufox_cls.return_value = mock_cm

    mock_page.goto.side_effect = (
        PlaywrightError(
            "Connection refused"
        )
    )

    with pytest.raises(
        RequestClientError,
        match="Browser request failed",
    ):
        await client.get(
            "https://example.com"
        )

    mock_context.close.assert_awaited_once()


@patch(
    "research_agent_mcp.services.request.camoufox.request_service.AsyncCamoufox"
)
@pytest.mark.asyncio
async def test_post_success(
    mock_camoufox_cls: MagicMock,
    client: CamoufoxRequestClient,
    browser_env: tuple[MagicMock, AsyncMock, MagicMock],
) -> None:
    mock_cm, mock_context, mock_page = browser_env
    mock_camoufox_cls.return_value = mock_cm

    payload = {
        "key": "value",
    }

    response = MagicMock()
    response.url = "https://example.com/api"
    response.status = 201
    response.headers = {
        "content-type": "application/json",
    }
    response.body = AsyncMock(
        return_value=b'{"ok": true}',
    )

    mock_page.request.post.return_value = response

    result = await client.post(
        response.url,
        data=payload,
    )

    assert result.url == response.url
    assert result.status_code == 201
    assert result.headers == response.headers
    assert result.content == b'{"ok": true}'

    mock_page.request.post.assert_awaited_once_with(
        url=response.url,
        data=payload,
        timeout=30000,
    )

    mock_context.close.assert_awaited_once()


@patch(
    "research_agent_mcp.services.request.camoufox.request_service.AsyncCamoufox"
)
@pytest.mark.asyncio
async def test_post_timeout(
    mock_camoufox_cls: MagicMock,
    client: CamoufoxRequestClient,
    browser_env: tuple[MagicMock, AsyncMock, MagicMock],
) -> None:
    mock_cm, mock_context, mock_page = browser_env
    mock_camoufox_cls.return_value = mock_cm

    mock_page.request.post.side_effect = (
        PlaywrightTimeoutError(
            "Timeout exceeded"
        )
    )

    with pytest.raises(
        RequestClientError,
        match="Request timed out",
    ):
        await client.post(
            "https://example.com/api"
        )

    mock_context.close.assert_awaited_once()


@patch(
    "research_agent_mcp.services.request.camoufox.request_service.AsyncCamoufox"
)
@pytest.mark.asyncio
async def test_post_playwright_error(
    mock_camoufox_cls: MagicMock,
    client: CamoufoxRequestClient,
    browser_env: tuple[MagicMock, AsyncMock, MagicMock],
) -> None:
    mock_cm, mock_context, mock_page = browser_env
    mock_camoufox_cls.return_value = mock_cm

    mock_page.request.post.side_effect = (
        PlaywrightError(
            "Connection refused"
        )
    )

    with pytest.raises(
        RequestClientError,
        match="Browser request failed",
    ):
        await client.post(
            "https://example.com/api"
        )

    mock_context.close.assert_awaited_once()


@patch(
    "research_agent_mcp.services.request.camoufox.request_service.AsyncCamoufox"
)
@pytest.mark.asyncio
async def test_context_closed_when_page_creation_fails(
    mock_camoufox_cls: MagicMock,
    client: CamoufoxRequestClient,
    browser_env: tuple[MagicMock, AsyncMock, MagicMock],
) -> None:
    mock_cm, mock_context, _ = browser_env
    mock_camoufox_cls.return_value = mock_cm

    mock_context.new_page.side_effect = (
        PlaywrightError(
            "Page failed"
        )
    )

    with pytest.raises(
        RequestClientError,
        match="Browser request failed",
    ):
        await client.get(
            "https://example.com"
        )

    mock_context.close.assert_awaited_once()
    mock_cm.__aexit__.assert_awaited_once()