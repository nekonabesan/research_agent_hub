from fastmcp import FastMCP
from typing import Any

from research_agent_mcp.models.filesystem import (
    ListFilesResponse, 
    ReadFileResponse
)
from research_agent_mcp.services.container_filesystem_service import (
    ContainerFilesystemService,
)

def register_container_filesystem_tools (
    mcp: FastMCP,
    service: ContainerFilesystemService
) -> None:
    @mcp.tool(
        name="list_container_files",
        description=(
            "get_pdf が生成したコンテナ内ドキュメントの一覧を取得する。"
            "論文本文を調査する場合に使用する。"
            "返却された filepath のみ read_container_file に渡すこと。"
        ),
    )
    def list_files(
        directory: str = "./workspace"
    ) -> ListFilesResponse:
        return service.list_files(
            directory
        )

    @mcp.tool(
        name="read_container_file",
        description=(
            "get_pdf が返した document_id を指定して論文本文を取得する。"
            "このツールは documents/<document_id>/document.md を自動的に読み込む。"
            "filepath やディレクトリパスを指定してはいけない。"
            "document_id は get_pdf の結果をそのまま使用すること。"
        ),
    )
    def read_file(
        document_id: str
    ) -> ReadFileResponse:
        return service.read_file(
            document_id=document_id
        )