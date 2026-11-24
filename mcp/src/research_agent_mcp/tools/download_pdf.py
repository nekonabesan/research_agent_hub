import logging

from fastmcp import FastMCP

from research_agent_mcp.models.common import ToolError
from research_agent_mcp.models.pdf import DownloadPdfResponse
from research_agent_mcp.services.download_pdf_service import DownloadPdfService

logger = logging.getLogger(__name__)

def register_download_pdf_tools (
    mcp: FastMCP,
    service: DownloadPdfService,
) -> None:
    """PDFダウンロードツールをMCPサーバーに登録します。

    Args:
        mcp: ツールを登録するMCPサーバー。
        service: PDFダウンロードサービス。
    """
    @mcp.tool(
        name="download_pdf",
        description="PDFファイルをダウンロードします。",
        tags={"pdf", "download"},
    )
    def download_pdf(
        url: str,
    ) -> DownloadPdfResponse:
        """指定されたURLからPDFファイルをダウンロードします。

        Args:
            url: ダウンロード元のURL

        Returns:
            保存したPDFファイルのパス
        """
        # ダウンロード結果を確認し、HTTPステータスコードが200でない場合は失敗として扱う。
        result = service.download(url)
        # HTTPステータスコードが200でない場合は、失敗をログに記録して空文字列を返す。
        if (result.status_code is None or int(result.status_code) != 200):
            logger.error("Failed to download PDF from %s: %s", url, result.error)
            # 失敗時は空文字列を返す。
            return DownloadPdfResponse(
                status="failed",
                status_code=result.status_code,
                url=url,
                error=ToolError(
                    code=result.error.code,
                    message=result.error.reason,
                ),
                filepath=None,
            )
        # 成功時は保存したPDFファイルのパスを返す。
        return DownloadPdfResponse(
            status="success",
            status_code=result.status_code,
            url=url,
            error=None,
            filepath=result.filepath,
        )
    
