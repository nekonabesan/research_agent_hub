"""
make mcp-test-file tests/unit/tool/test_get_pdf.py
"""
import unittest
from unittest.mock import AsyncMock, MagicMock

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
