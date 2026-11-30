"""
make mcp-test-file tests/unit/service/test_download_pdf_service.py
"""

import tempfile
import unittest
from unittest.mock import AsyncMock

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.download_pdf_service import DownloadPdfService
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)

class TestDownloadPdfService(unittest.IsolatedAsyncioTestCase):
    async def test_download_saves_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            mock_client = AsyncMock(spec=RequestClient)
            content = b"%PDF-1.4\n"
            url = "https://example.com/paper.pdf"

            mock_client.download.return_value = RequestResponse(
                url=url,
                status_code=200,
                headers={"content-type": "application/pdf"},
                content=content,
            )

            service = DownloadPdfService(request_client=mock_client)
            service.pdf_download_path = directory

            result = await service.download(url)
            self.assertIsNone(result.error, msg=f"Actual error: {result.error}")
            filepath = result.filepath

            self.assertEqual(result.status, "success")
            self.assertEqual(result.status_code, 200)
            self.assertIsNone(result.error)
            self.assertIsNotNone(filepath)
            assert filepath is not None
            self.assertTrue(filepath.endswith(".pdf"))
            with open(filepath, "rb") as pdf_file:
                self.assertEqual(pdf_file.read(), content)
            mock_client.download.assert_awaited_once_with(url)

    async def test_download_http_error_returns_failed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            mock_client = AsyncMock(spec=RequestClient)
            url = "https://example.com"

            mock_client.download.return_value = RequestResponse(
                url=url,
                status_code=404,
                headers={"content-type": "text/html"},
                content=b"Not Found",
            )

            service = DownloadPdfService(request_client=mock_client)
            service.pdf_download_path = directory

            result = await service.download(url)

            self.assertEqual(result.status, "failed")
            self.assertEqual(result.status_code, 404)
            self.assertIsNotNone(result.error)
            self.assertIsNone(result.filepath)

    async def test_download_invalid_content_type_returns_failed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            mock_client = AsyncMock(spec=RequestClient)
            url = "https://example.com"

            mock_client.download.return_value = RequestResponse(
                url=url,
                status_code=200,
                headers={"content-type": "text/html"},
                content=b"<html>Not a PDF</html>",
            )

            service = DownloadPdfService(request_client=mock_client)
            service.pdf_download_path = directory

            result = await service.download(url)

            self.assertEqual(result.status, "failed")
            self.assertEqual(result.status_code, 200)
            self.assertIsNotNone(result.error)
            assert result.error is not None
            self.assertIn("invalid_content_type", result.error.message)
            self.assertIsNone(result.filepath)

    async def test_download_request_client_error_returns_failed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            mock_client = AsyncMock(spec=RequestClient)
            url = "https://example.com"
            mock_client.download.side_effect = RequestClientError("Download timed out")

            service = DownloadPdfService(request_client=mock_client)
            service.pdf_download_path = directory

            result = await service.download(url)

            self.assertEqual(result.status, "failed")
            self.assertIsNone(result.status_code)
            self.assertIsNotNone(result.error)
            assert result.error is not None
            self.assertEqual(result.error.message, "Download timed out")
            self.assertIsNone(result.filepath)
