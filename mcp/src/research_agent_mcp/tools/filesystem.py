from fastmcp import FastMCP

from research_agent_mcp.models.filesystem import (
    FilesystemError,
    FileEntry,
    ListFilesResponse,
    ReadFileResponse,
    WriteFileResponse,
)
from research_agent_mcp.services.filesystem_service import FilesystemService


def register_filesystem_tools(
    mcp: FastMCP,
    service: FilesystemService,
    *,
    write_enabled: bool = False,
) -> None:
    """共通のアプリケーションサーバーにファイルツールを登録する。

    書き込みツールは明示的に有効化されるまで公開しない。これにより読み取り専用の
    構成では、呼び出し後に拒否するのではなく、ツール一覧にも書き込み機能を出さない。
    """

    # タグはクライアント向けの分類情報であり、書き込み可否は設定値で制御する。
    @mcp.tool(
        name="list_files",
        description="設定されたワークスペース内のディレクトリ項目を一覧表示します。",
        tags={"filesystem", "read-only"},
    )
    def list_files(directory: str = ".") -> ListFilesResponse:
        """ワークスペース内の項目を一覧表示する。

        Args:
            directory: ワークスペースからの相対ディレクトリ。絶対パスや
                設定ルート外に解決されるパスは拒否される。
        """
        return service.list_files(directory)

    @mcp.tool(
        name="read_file",
        description=(
            "filepath は list_files または get_pdf が返した"
            "相対パスのみ指定すること"
            "絶対パスは禁止する"
        ),
        tags={"filesystem", "read-only"},
    )
    def read_file(filepath: str) -> ReadFileResponse:
        """ワークスペース内のファイルを読み込む。

        Args:
            filepath: ワークスペースからの相対ファイルパス。絶対パスや
                設定ルート外に解決されるパスは拒否される。
        """
        return service.read_file(filepath)

    if write_enabled:

        @mcp.tool(
            name="write_file",
            description="設定されたワークスペース内にUTF-8ファイルを書き込みます。",
            tags={"filesystem", "write"},
        )
        def write_file(filepath: str, content: str) -> WriteFileResponse:
            """ワークスペース内のファイルに書き込む。

            Args:
                filepath: ワークスペースからの相対保存先。絶対パスや
                    設定ルート外に解決されるパスは拒否される。
                content: UTF-8で保存するテキスト。
            """
            return service.write_file(filepath, content)