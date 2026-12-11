import logging

import httpx
from fastmcp import FastMCP

from research_agent_mcp.models.common import ToolError
from research_agent_mcp.models.pdf import GetPdfResponse
from research_agent_mcp.services.document_exruct_service import DocumentExructService
from research_agent_mcp.services.document_registry_service import DocumentRegistryService
from research_agent_mcp.services.download_pdf_service import DownloadPdfService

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
        stage = "download"
        try:
            # PDF取得。
            pdf_result = await download_pdf_service.download(
                url=url,
            )
            # PDF取得に失敗した場合は、構造化ドキュメントへの変換を行わない
            if pdf_result.status != "success":
                detail = pdf_result.error.message if pdf_result.error else pdf_result.reason
                status = (
                    f"（HTTPステータス: {pdf_result.status_code}）"
                    if pdf_result.status_code is not None and pdf_result.status_code != 200
                    else ""
                )
                return _build_error_response(
                    code="download_failed",
                    message=f"PDFのダウンロードに失敗しました{status}: {detail or '詳細不明'}",
                )
            # PDF取得に成功した場合のみ、構造化ドキュメントへの変換を行う
            stage = "conversion"
            result = document_exruct_service.document_exruct(
                file_path=pdf_result.filepath,
            )
            # 変換結果を返す
            response = document_registry_service.to_get_pdf_response(result=result)
            if response.status != "success":
                detail = response.error.message if response.error else "詳細不明"
                return _build_error_response(
                    code="conversion_failed",
                    message=f"DoclingによるPDF変換に失敗しました: {detail}",
                )
            return response
        except httpx.TimeoutException:
            logger.warning("PDF %s timed out: %s", stage, url)
            label = "DoclingによるPDF変換" if stage == "conversion" else "PDFのダウンロード"
            return _build_error_response(
                code=f"{stage}_timeout",
                message=f"{label}がタイムアウトしました。時間をおいて再試行してください。",
            )
        except httpx.HTTPStatusError as e:
            logger.warning("HTTP error (%s) during PDF %s: %s", e.response.status_code, stage, url)
            label = "DoclingによるPDF変換" if stage == "conversion" else "PDFのダウンロード"
            return _build_error_response(
                code=f"{stage}_http_error",
                message=f"{label}に失敗しました（HTTPステータス: {e.response.status_code}）。",
            )
        except httpx.RequestError as e:
            logger.warning("Network error during PDF %s (%s): %s", stage, e, url)
            label = "DoclingによるPDF変換" if stage == "conversion" else "PDFのダウンロード"
            return _build_error_response(
                code=f"{stage}_network_error",
                message=f"ネットワークエラーにより{label}ができませんでした。",
            )
        except FileNotFoundError as e:
            logger.error("File not found during PDF %s: %s", stage, e)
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