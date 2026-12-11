"""
make mcp-test-file tests/unit/tool/test_get_pdf.py
"""
import unittest
from unittest.mock import AsyncMock, MagicMock

import httpx
from fastmcp import FastMCP

from research_agent_mcp.models.common import ToolError
from research_agent_mcp.models.pdf import DownloadPdfData, GetPdfResponse
from research_agent_mcp.tools.get_pdf import register_get_pdf_tool


class TestGetPdfTool(unittest.IsolatedAsyncioTestCase):
    async def test_get_pdf_success(self) -> None:
        mcp = FastMCP("test")
        mock_download_service = MagicMock()
        mock_download_service.download = AsyncMock(
            return_value=DownloadPdfData(
                status="success",
                status_code=200,
                url="https://example.com",
                error=None,
                filepath="/tmp/paper.pdf",
            )
        )
        mock_extract_service = MagicMock()
        mock_extract_service.document_exruct.return_value = {"text": "extracted"}

        expected_response = GetPdfResponse(
            status="success",
            document_id="doc-123",
            resource_path="docs/doc-123.md",
            markdown="# Title",
            abstract="Abstract",
            error=None,
        )
        mock_registry_service = MagicMock()
        mock_registry_service.to_get_pdf_response.return_value = expected_response

        register_get_pdf_tool(
            mcp=mcp,
            download_pdf_service=mock_download_service,
            document_exruct_service=mock_extract_service,
            document_registry_service=mock_registry_service,
        )

        # FastMCP に登録されたツールを取得して実行
        tool = await mcp.get_tool("get_pdf")
        result = await tool.run({"url": "https://example.com"})

        mock_download_service.download.assert_awaited_once_with(
            url="https://example.com"
        )
        mock_extract_service.document_exruct.assert_called_once_with(
            file_path="/tmp/paper.pdf"
        )
        self.assertEqual(result.structured_content["status"], "success")

    async def test_get_pdf_download_failed(self) -> None:
        mcp = FastMCP("test")
        mock_download_service = MagicMock()
        mock_download_service.download = AsyncMock(
            return_value=DownloadPdfData(
                status="failed",
                status_code=404,
                url="https://example.com",
                error=ToolError(code="404", message="http_404"),
                filepath=None,
            )
        )
        mock_extract_service = MagicMock()
        mock_registry_service = MagicMock()

        register_get_pdf_tool(
            mcp=mcp,
            download_pdf_service=mock_download_service,
            document_exruct_service=mock_extract_service,
            document_registry_service=mock_registry_service,
        )

        tool = await mcp.get_tool("get_pdf")
        result = await tool.run({"url": "https://example.com"})

        mock_extract_service.document_exruct.assert_not_called()
        self.assertEqual(result.structured_content["status"], "failed")
        self.assertEqual(result.structured_content["error"]["code"], "download_failed")
        self.assertIn("404", result.structured_content["error"]["message"])

    async def test_download_403_and_docling_504_are_distinct(self) -> None:
        mcp = FastMCP("test")
        download = MagicMock()
        download.download = AsyncMock(return_value=DownloadPdfData(
            status="failed", status_code=403, url="https://example.com/a.pdf",
            error=ToolError(code="403", message="http_403"), filepath=None,
        ))
        extract = MagicMock()
        register_get_pdf_tool(mcp, download, extract, MagicMock())
        tool = await mcp.get_tool("get_pdf")
        result = await tool.run({"url": "https://example.com/a.pdf"})
        self.assertEqual(result.structured_content["error"]["code"], "download_failed")
        self.assertIn("403", result.structured_content["error"]["message"])
        extract.document_exruct.assert_not_called()

        download.download.return_value = DownloadPdfData(
            status="success", status_code=200, url="https://example.com/a.pdf",
            error=None, filepath="/tmp/paper.pdf",
        )
        request = httpx.Request("POST", "http://docling/v1/convert/file")
        response = httpx.Response(504, request=request)
        extract.document_exruct.side_effect = httpx.HTTPStatusError(
            "gateway timeout", request=request, response=response,
        )
        result = await tool.run({"url": "https://example.com/a.pdf"})
        self.assertEqual(result.structured_content["error"]["code"], "conversion_http_error")
        self.assertIn("Docling", result.structured_content["error"]["message"])
        self.assertIn("504", result.structured_content["error"]["message"])

    async def test_docling_timeout_is_distinct_from_download_timeout(self) -> None:
        mcp = FastMCP("test")
        download = MagicMock()
        download.download = AsyncMock(return_value=DownloadPdfData(
            status="success", status_code=200, url="https://example.com/a.pdf",
            error=None, filepath="/tmp/paper.pdf",
        ))
        extract = MagicMock()
        extract.document_exruct.side_effect = httpx.ReadTimeout("timeout")
        register_get_pdf_tool(mcp, download, extract, MagicMock())
        tool = await mcp.get_tool("get_pdf")
        result = await tool.run({"url": "https://example.com/a.pdf"})
        self.assertEqual(result.structured_content["error"]["code"], "conversion_timeout")
        self.assertIn("Docling", result.structured_content["error"]["message"])
