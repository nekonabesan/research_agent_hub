# mcp/src/research_agent_mcp/services/document_registry_service.py
from pathlib import Path

from research_agent_mcp.models.common import ToolError
from research_agent_mcp.models.pdf import GetPdfResponse
from research_agent_mcp.models.document import DocumentPackageResponse


class DocumentRegistryService:

    """
    DocumentPackageResponse を
    GetPdfResponse に変換するアダプタ。
    """

    def to_get_pdf_response(
        self,
        result: DocumentPackageResponse,
    ) -> GetPdfResponse:
        # 変換に失敗した場合は、エラー情報を引き継いで返す。
        if result.status != "success":
            # 変換失敗とエラーを区別するため、status は "error" とする。
            return GetPdfResponse(
                status="error",
                document_id=None,
                resource_path=None,
                markdown=None,
                abstract=None,
                error=result.error,
            )
        # 変換結果からドキュメント情報を取得する。
        data = result.data
        # data がない場合は、ドキュメント情報が欠落したエラーを返す。
        if data is None:
            # ドキュメント情報が欠落している場合は、エラーとして返す。
            return GetPdfResponse(
                status="error",
                document_id=None,
                resource_path=None,
                markdown=None,
                abstract=None,
                error=ToolError(
                    code="invalid_document",
                    message="Document data is missing",
                ),
            )
        # 出力先のMarkdownファイルを読み込み、失敗しても変換結果は返す。
        resource_path = (
            f"{data.output_dir}/document.md"
        )
        # 読み込みに失敗した場合は、markdown を None のままにする。
        markdown = None
        # MarkdownファイルをUTF-8で読み込む。
        try:
            markdown = Path(
                resource_path
            ).read_text(
                encoding="utf-8",
            )
        except Exception:
            pass
        # Markdownの読み込みに失敗しても、変換結果を返す。
        return GetPdfResponse(
            status="success",
            document_id=data.document_id,
            resource_path=resource_path,
            markdown=markdown,
            abstract=None,
            error=None,
        )