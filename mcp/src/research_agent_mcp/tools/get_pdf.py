import logging

from fastmcp import FastMCP

from research_agent_mcp.models.pdf import GetPdfResponse
from research_agent_mcp.services.download_pdf_service import DownloadPdfService
from research_agent_mcp.services.document_exruct_service import DocumentExructService
from research_agent_mcp.services.document_registry_service import DocumentRegistryService

logger = logging.getLogger(__name__)


def register_get_pdf_tool(
    mcp: FastMCP,
    download_pdf_service: DownloadPdfService,
    document_exruct_service: DocumentExructService,
    document_registry_service: DocumentRegistryService,
) -> None:

    @mcp.tool(
        name="get_pdf",
        description=(
            "PDFを取得して構造化ドキュメントへ変換する。"
            "論文を読む場合はこちらを利用する。"
        ),
    )
    def get_pdf(
        url: str,
    ) -> GetPdfResponse:
        # PDF取得。
        pdf_result = download_pdf_service.download(
            url=url,
        )
        # PDF取得に失敗した場合は、構造化ドキュメントへの変換を行わない
        if pdf_result.status != "success":
            return GetPdfResponse(
                status="failed",
                document_id=None,
                resource_path=None,
                markdown=None,
                abstract=None,
                error=pdf_result.error,
            )
        # PDF取得に成功した場合のみ、構造化ドキュメントへの変換を行う
        result = document_exruct_service.document_exruct(
            file_path=pdf_result.filepath,
        )
        # 変換結果を返す
        return document_registry_service.to_get_pdf_response(
            result=result,
        )