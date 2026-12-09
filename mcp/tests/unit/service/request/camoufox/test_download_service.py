"""
make mcp-test-file tests/unit/service/request/camoufox/test_download_service.py
"""
# mcp/tests/unit/service/request/camoufox/test_download_service.py

import asyncio
import tempfile

from pathlib import Path
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from research_agent_mcp.models.camoufox.request_models import (
    ValidationStatus,
)
from research_agent_mcp.services.request.camoufox.download_service import (
    CamoufoxDownloadService,
)
from research_agent_mcp.services.request.request_client import (
    RequestClientError,
)


@pytest.fixture
def client() -> CamoufoxDownloadService:
    return CamoufoxDownloadService()


@pytest.fixture
def browser_env() -> tuple[MagicMock, AsyncMock, MagicMock]:
    mock_page = MagicMock()
    mock_page.goto = AsyncMock()
    mock_page.wait_for_event = AsyncMock()
    mock_page.on = MagicMock()
    mock_page.remove_listener = MagicMock()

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


async def _wait_forever(
    *args,
    **kwargs,
) -> None:
    await asyncio.Event().wait()


@patch(
    "research_agent_mcp.services.request.camoufox.request_service.AsyncCamoufox"
)
@pytest.mark.asyncio
async def test_download_event_timeout_is_reported(
    mock_camoufox_cls: MagicMock,
    client: CamoufoxDownloadService,
    browser_env: tuple[
        MagicMock,
        AsyncMock,
        MagicMock,
    ],
) -> None:
    mock_cm, mock_context, mock_page = browser_env
    mock_camoufox_cls.return_value = mock_cm

    response = MagicMock()
    response.url = "https://example.com/paper"
    response.status = 200
    response.headers = {
        "content-type": "application/pdf",
    }
    response.body = AsyncMock(
        return_value=b"%PDF-1.4"
    )

    mock_page.goto.return_value = response

    mock_page.wait_for_event.side_effect = (
        PlaywrightTimeoutError("timeout")
    )

    with pytest.raises(
        RequestClientError,
        match=r"Download failed: https://example\.com/paper",
    ):
        await client.download(
            response.url
        )

    mock_context.close.assert_awaited_once()


@patch(
    "research_agent_mcp.services.request.camoufox.request_service.AsyncCamoufox"
)
@pytest.mark.asyncio
async def test_download_event_success(
    mock_camoufox_cls: MagicMock,
    client: CamoufoxDownloadService,
    browser_env: tuple[MagicMock, AsyncMock, MagicMock],
) -> None:
    mock_cm, mock_context, mock_page = browser_env
    mock_camoufox_cls.return_value = mock_cm

    handlers: dict[str, object] = {}

    mock_page.on.side_effect = (
        lambda event, handler:
        handlers.update({event: handler})
    )

    response = MagicMock()
    response.url = "https://example.com/file.pdf"
    response.status = 200
    response.headers = {
        "content-type": "application/pdf",
    }
    response.frame = mock_page.main_frame
    response.request.is_navigation_request.return_value = True

    with tempfile.TemporaryDirectory() as tmp_dir:
        pdf_file = Path(tmp_dir) / "sample.pdf"
        pdf_file.write_bytes(
            b"%PDF-1.4 test"
        )

        download = MagicMock()
        download.path = AsyncMock(
            return_value=str(pdf_file)
        )

        event_seen = asyncio.Event()

        async def wait_download(
            *args,
            **kwargs,
        ):
            await event_seen.wait()
            return download

        async def goto_download(
            *args,
            **kwargs,
        ):
            handlers["response"](response)
            event_seen.set()
            raise PlaywrightError(
                "Page.goto: Download is starting"
            )

        mock_page.wait_for_event.side_effect = (
            wait_download
        )

        mock_page.goto.side_effect = (
            goto_download
        )

        with patch.object(
            client.xml_validator,
            "validate",
            return_value=MagicMock(
                status=ValidationStatus.VALID,
            ),
        ):
            result = await client.download(
                response.url
            )

        assert (
            result.content
            == b"%PDF-1.4 test"
        )


@patch(
    "research_agent_mcp.services.request.camoufox.request_service.AsyncCamoufox"
)
@pytest.mark.asyncio
async def test_invalid_xml_response(
    mock_camoufox_cls: MagicMock,
    client: CamoufoxDownloadService,
    browser_env: tuple[MagicMock, AsyncMock, MagicMock],
) -> None:
    mock_cm, _, mock_page = browser_env
    mock_camoufox_cls.return_value = mock_cm

    response = MagicMock()
    response.url = "https://example.com/feed"
    response.status = 200
    response.headers = {
        "content-type": "application/xml",
    }
    response.body = AsyncMock(
        return_value=b"<feed>"
    )

    mock_page.goto.return_value = response
    mock_page.wait_for_event.side_effect = (
        _wait_forever
    )

    with patch.object(
        client.xml_validator,
        "validate",
        return_value=MagicMock(
            status=ValidationStatus.INVALID,
            error_message="Invalid XML",
        ),
    ):
        with pytest.raises(
            RequestClientError,
            match="Invalid XML",
        ):
            await client.download(
                response.url
            )


@patch(
    "research_agent_mcp.services.request.camoufox.request_service.AsyncCamoufox"
)
@pytest.mark.asyncio
async def test_download_timeout(
    mock_camoufox_cls: MagicMock,
    client: CamoufoxDownloadService,
    browser_env: tuple[MagicMock, AsyncMock, MagicMock],
) -> None:
    mock_cm, _, mock_page = browser_env
    mock_camoufox_cls.return_value = mock_cm

    mock_page.goto.side_effect = (
        PlaywrightError(
            "Page.goto: Download is starting"
        )
    )

    mock_page.wait_for_event.side_effect = (
        PlaywrightTimeoutError("timeout")
    )

    with pytest.raises(
        RequestClientError,
        match="Download timed out|Download failed: https://example.com",
    ):
        await client.download(
            "https://example.com"
        )