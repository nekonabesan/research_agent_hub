from typing import Any
from fastmcp import FastMCP

from research_agent_mcp.config.settings import Settings
from research_agent_mcp.models.common import ToolError
from research_agent_mcp.models.document import DocumentPackageData
from research_agent_mcp.services.document_exruct_service import DocumentExructService


def register_document_exruct(
    mcp: FastMCP,
    service: DocumentExructService,
) -> dict[str, Any]:
    """
    PDFやExcel等のドキュメントを解析し、AIが理解しやすい構造化パッケージ（Markdown, JSON, 図画像, 表CSV）を生成
    戻り値としてUUID、出力先ディレクトリ、および目次・リソース一覧を含むメタデータ（datapackage）を返す

    Args:
        file_path: 変換対象ドキュメントのファイルパス（PDF, XLSX, DOCX等）
        workspace_dir: 構造化データの保存先ベースディレクトリ（デフォルト: workspace/documents）
    """
    @mcp.tool(
            name="document_exruct",
            description="PDFやExcel等のドキュメントを解析し、構造化パッケージを生成します。",
            tags={"document", "extract"},
        )
    def document_exruct(
        file_path: str, 
        workspace_dir: str = Settings().workspace_root / "documents",
    ) -> dict[str, Any]:
        """
        ドキュメントを解析し、構造化パッケージを生成
        """
        return service.document_exruct(
            file_path=file_path, 
            workspace_dir=workspace_dir
        )
