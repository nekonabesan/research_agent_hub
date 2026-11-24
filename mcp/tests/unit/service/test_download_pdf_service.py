"""
make mcp-test-file tests/unit/service/test_download_pdf_service.py
"""
import asyncio
import httpx
import json
import os
import tempfile
import unittest

from collections.abc import (
    Awaitable, 
    Callable, 
    Sequence
)
from unittest.mock import AsyncMock, patch

from research_agent_mcp.models.common import ToolError
from research_agent_mcp.models.pdf import DownloadPdfData
from research_agent_mcp.services.download_pdf_service import DownloadPdfService

class TestDownloadPdfService(unittest.TestCase):
    def test_download_saves_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            service = DownloadPdfService()
            service.pdf_download_path = directory
            content = b"%PDF-1.4\n"
            url = "https://example.com/paper.pdf"
            # httpx.Clientをモックし、PDFのContent-Typeと本文を持つレスポンスを返す。
            with patch(
                "research_agent_mcp.services.download_pdf_service.httpx.Client"
            ) as mock_get:
                mock_get.return_value.__enter__.return_value.get.return_value = httpx.Response(
                    status_code=200,
                    headers={"Content-Type": "application/pdf"},
                    content=content,
                    request=httpx.Request("GET", url),
                )
                result = service.download(url)
                filepath = result.filepath
            # 保存先がPDF拡張子で、内容が元のバイト列と一致することを確認する。
            self.assertIsNotNone(filepath)
            assert filepath is not None
            self.assertTrue(filepath.endswith(".pdf"))
            self.assertEqual(result.status, "success")
            self.assertEqual(result.status_code, 200)
            with open(filepath, "rb") as pdf_file:
                self.assertEqual(pdf_file.read(), content)
                