import httpx 
import logging

from pathlib import Path
from fastmcp import FastMCP

from research_agent_mcp.models.pdf import GetPdfResponse
from research_agent_mcp.models.common import ToolError
from research_agent_mcp.services.download_pdf_service import DownloadPdfService
from research_agent_mcp.services.document_exruct_service import DocumentExructService
from research_agent_mcp.services.document_registry_service import DocumentRegistryService

logger = logging.getLogger(__name__)

def _build_error_response(code: str, message: str) -> GetPdfResponse:
    """
    失敗時のレスポンス生成を共通化
    Args:
        code: エラーコード。
        message: エラーメッセージ。

    Returns:
        GetPdfResponse: 失敗時の共通レスポンス。
    """
    return GetPdfResponse(
        status="failed",
        document_id=None,
        resource_path=None,
        markdown=None,
        abstract=None,
        error=ToolError(
            code=code, 
            message=message
        ),
    )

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
    async def get_pdf(
        url: str,
    ) -> GetPdfResponse:
        try:
            # PDF取得。
            pdf_result = await download_pdf_service.download(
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
                result=result
            )
        except httpx.TimeoutException:
            logger.warning("PDF download timed out: %s", url)
            return _build_error_response(
                code="download_timeout",
                message="PDFのダウンロードがタイムアウトしました。時間をおいて再試行してください。",
            )
        except httpx.HTTPStatusError as e:
            logger.warning("HTTP error (%s) downloading PDF: %s", e.response.status_code, url)
            return _build_error_response(
                code="http_error",
                message=f"PDFの取得に失敗しました（HTTPステータス: {e.response.status_code}）。",
            )
        except httpx.RequestError as e:
            logger.warning("Network error downloading PDF (%s): %s", url, e)
            return _build_error_response(
                code="network_error",
                message="ネットワークエラーによりPDFを取得できませんでした。",
            )
        except FileNotFoundError as e:
            logger.error("Downloaded PDF file not found: %s", pdf_result.filepath)
            return _build_error_response(
                code="file_not_found",
                message="ダウンロードされたPDFファイルが見つかりません。",
            )
        except PermissionError:
            logger.error("Permission denied reading PDF: %s", pdf_result.filepath)
            return _build_error_response(
                code="permission_denied",
                message="PDFファイルへのアクセス権限がありません。",
            )
        except ValueError as e:
            # パスワード保護やフォーマット不正・破損などを想定
            logger.warning("Invalid or corrupted PDF format (%s): %s", pdf_result.filepath, e)
            return _build_error_response(
                code="invalid_pdf_format",
                message=f"PDFの解析に失敗しました（破損または非対応形式の可能性があります）: {e}",
            )
        except Exception as e:
            logger.exception("Failed to get PDF")
            return _build_error_response(
                code="internal_error",
                message=str(e),
            )