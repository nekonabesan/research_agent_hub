from pathlib import Path
import logging

from research_agent_mcp.config.settings import Settings
from research_agent_mcp.models.filesystem import (
    FilesystemError,
    ReadFileResponse,
    ListFilesResponse,
    FileEntry,
    FilesystemError,
)

logger = logging.getLogger(__name__)


class ContainerFilesystemService:

    def __init__(
        self,
    ) -> None:
        self.settings = Settings()
        self.workspace_root = self.settings.workspace_root + "documents"
        self.workspace_root_path = (
            Path(self.settings.workspace_root)
            / "documents"
        ).resolve()

    def _resolve_path(
        self,
        relative_path: str,
    ) -> Path:
        """
        Resolve the given relative path within the workspace.
        Ensures that the resolved path is within the workspace root.

        Args:
            relative_path (str): The relative path to resolve.
        Returns:
            Path: The resolved absolute path within the workspace.
        Raises:
            PermissionError: If the resolved path is outside the workspace.
        """
        # 指定された相対パスをワークスペースのルートを基準に解決しパスがワークスペースの範囲内に収まるようにする
        path = (self.workspace_root_path / relative_path).resolve()
        # ワークスペースの範囲内に収まるか確認する
        try:
            # ワークスペースのルートからの相対パスを取得しようとする
            path.relative_to(self.workspace_root_path)
        except ValueError:
            logger.exception(
                "Attempted to access path outside workspace: %s",
                relative_path,
            )
            raise PermissionError(f"Outside workspace: {relative_path}")

        return path

    def list_files(
        self,
        directory: str = ".",
    ) -> ListFilesResponse:
        # 指定されたディレクトリのファイル一覧を取得する
        try:
            """
            List files in the specified directory within the workspace.
            Returns a ListFilesResponse object containing the status,
            directory, entries, and any error information.
            
            Args:
                directory (str): The relative path of the directory to list.
            Returns:
                ListFilesResponse: The response object containing the status,
                directory, entries, and any error information.
            """
            # 指定されたディレクトリのパスを解決する
            target = self._resolve_path(
                directory
            )
            # ディレクトリ内のエントリを取得する
            entries = sorted(
                [
                    FileEntry(
                        name=p.name,
                        is_file=p.is_file(),
                        is_directory=p.is_dir(),
                    )
                    for p in target.iterdir()
                ],
                key=lambda x: x.name,
            )
            # ファイル一覧を取得した後に成功レスポンスを返す
            return ListFilesResponse(
                status="success",
                entries=entries,
                directory=directory,
                error=None
            )
        except FileNotFoundError:
            logger.warning(
                "Directory not found: %s",
                directory,
            )
            return ListFilesResponse(
                status="error",
                directory=directory,
                entries=[],
                error=FilesystemError(
                    code="file_not_found",
                    message="Directory not found"
                )
            )
        except Exception as e:
            logger.exception("list_files failed for directory: %s %s", directory, e)
            return ListFilesResponse(
                status="error",
                directory=directory,
                entries=[],
                error=FilesystemError(
                    code="unknown_error",
                    message="Unknown error"
                )
            )

    def read_file(
        self,
        document_id: str,
    ) -> ReadFileResponse:
        """
        Read the contents of the specified file within the workspace.
        Returns a ReadFileResponse object containing the status,
        document_id, content, and any error information.

        Args:
            document_id (str): The ID of the document to read.
        Returns:
            ReadFileResponse: The response object containing the status,
            document_id, content, and any error information.
        """
        try:
            filepath = f"{document_id}/document.md"
            # ファイルパスを解決する
            target = self._resolve_path(filepath)
            logger.warning("Resolved file path: %s", target)
            # ファイルの内容を読み込む
            content = target.read_text(
                encoding="utf-8"
            )
            logger.warning(
                "exists=%s is_file=%s",
                target.exists(),
                target.is_file(),
            )

            content = target.read_text(
                encoding="utf-8"
            )

            logger.warning(
                "content_len=%s",
                len(content),
            )
            # 成功レスポンスを返す
            return ReadFileResponse(
                status="success",
                filepath=filepath,
                content=content,
                error=None,
            )
        except FileNotFoundError:
            logger.warning(
                "File not found: %s",
                filepath,
            )
            return ReadFileResponse(
                status="error",
                filepath=filepath,
                content="",
                error=FilesystemError(
                    code="file_not_found",
                    message="File not found"
                )
            )
        except PermissionError:
            logger.warning("Permission denied: %s", filepath)
            return ReadFileResponse(
                status="error",
                filepath=filepath,
                content="",
                error=FilesystemError(
                    code="permission_denied",
                    message="Permission denied"
                )
            )
        except Exception as e:
            logger.exception(f"read_file failed {e}")
            return ReadFileResponse(
                status="error",
                filepath=filepath,
                content="",
                error=FilesystemError(
                    code="unknown_error",
                    message="Unknown error"
                )
            )