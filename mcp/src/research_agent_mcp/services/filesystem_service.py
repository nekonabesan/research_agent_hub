import logging

from pathlib import Path

from research_agent_mcp.models.filesystem import (
    FilesystemError,
    FileEntry,
    ListFilesResponse,
    ReadFileResponse,
    WriteFileResponse,
)

logger = logging.getLogger(__name__)

class FilesystemService:
    """設定されたワークスペース内だけを操作するファイルサービス。"""

    def __init__(self, root: Path) -> None:
        # ルート自体を絶対パスに固定し、以降の境界判定の基準にする。
        self.root = root.expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_path(self, relative_path: str) -> Path:
        """入力をワークスペース内の実パスに解決し、境界外を拒否する。"""
        candidate = Path(relative_path)
        if candidate.is_absolute():
            logger.warning("Rejected absolute path: %s", relative_path)
            raise ValueError("Absolute paths are not allowed")

        # resolve()により既存のシンボリックリンクもたどってから境界を確認する。
        resolved = (self.root / candidate).resolve()
        if not resolved.is_relative_to(self.root):
            logger.warning("Rejected path outside filesystem root: %s", relative_path)
            raise PermissionError("Path is outside the configured filesystem root")
        return resolved

    def list_files(self, directory: str = ".") -> ListFilesResponse:
        """
        ワークスペース相対のディレクトリにある項目名をソートして返す。
        """
        try:
            path = self._resolve_path(directory)
            if not path.exists():
                return ListFilesResponse(
                    status="error",
                    directory=directory,
                    error=FilesystemError(
                        code="file_not_found",
                        message=f"{directory} does not exist",
                    ),
                )
            if not path.is_dir():
                raise NotADirectoryError(f"{directory} is not a directory")

            return ListFilesResponse(
                status="success",
                directory=directory,
                entries=[
                    FileEntry(name=item.name)
                    for item in sorted(path.iterdir(), key=lambda item: item.name)
                ],
                error=None,
            )
        except FileNotFoundError:
            logger.exception("Directory not found: %s", directory)
            return ListFilesResponse(
                status="error",
                directory=directory,
                error=FilesystemError(
                    code="file_not_found",
                    message=f"{directory} does not exist",
                ),
            )
        except NotADirectoryError:
            logger.exception("Not a directory: %s", directory)
            return ListFilesResponse(
                status="error",
                directory=directory,
                error=FilesystemError(
                    code="not_a_directory",
                    message=f"{directory} is not a directory",
                ),
            )

    def read_file(
        self,
        filepath: str,
    ) -> ReadFileResponse:
        """
        ワークスペース相対のファイルをUTF-8で読み込み、結果を辞書で返す。

        Args:
            filepath: ワークスペースからの相対ファイルパス。絶対パスや
                設定ルート外に解決されるパスは拒否される。

        Returns:
            status が success または error の結果。失敗時は reason に
            file_not_found、not_a_file、absolute_path_not_allowed、
            path_outside_root のいずれかを設定する。
        """
        try:
            # _resolve_path()は絶対パスとワークスペース外への解決を例外で拒否する。
            path = self._resolve_path(filepath)
            # 存在確認と読み込みの前に、ディレクトリをファイルとして扱わないようにする。
            if not path.exists():
                logger.warning("File not found: %s", filepath)
                # 存在しないパスは読み込まず、失敗理由を返す
                return ReadFileResponse(
                    status="error",
                    filepath=filepath,
                    content="",
                    error=FilesystemError(
                        code="file_not_found",
                        message=f"{filepath} does not exist",
                    ),
                )
            # ディレクトリはファイルとして読み込まず、失敗理由を返す
            if not path.is_file():
                logger.warning("Not a file: %s", filepath)
                # ディレクトリなどはファイルとして読み込まず、失敗理由を返す
                return ReadFileResponse(
                    status="error",
                    filepath=filepath,
                    content="",
                    error=FilesystemError(
                        code="not_a_file",
                        message=f"{filepath} is not a file",
                    ),
                )
            # 読み込みに成功した場合は、ワークスペース相対パスと内容を返す
            return ReadFileResponse(
                status="success",
                filepath=path.relative_to(
                    self.root
                ).as_posix(),
                content=path.read_text(
                    encoding="utf-8",
                ),
            )
        except ValueError:
            # 絶対パスは拒否し、失敗理由を返す
            return ReadFileResponse(
                status="error",
                filepath=filepath,
                content="",
                error=FilesystemError(
                    code="absolute_path_not_allowed",
                    message=f"{filepath} is an absolute path",
                ),
            )
        except PermissionError:
            # ワークスペース外への解決は拒否し、失敗理由を返す
            return ReadFileResponse(
                status="error",
                filepath=filepath,
                content="",
                error=FilesystemError(
                    code="permission_denied",
                    message=f"{filepath} resolves outside the workspace",
                ),
            )

    def write_file(
        self, 
        filepath: str, 
        content: str
    ) -> WriteFileResponse:
        """
        ワークスペース相対のファイルを書き込み、相対パスを返す
        """
        try:
            # 親ディレクトリ作成後にもう一度解決し、作成されたリンクも境界確認する。
            path = self._resolve_path(filepath)
            path.parent.mkdir(parents=True, exist_ok=True)
            # 親ディレクトリ作成後にもう一度解決し、作成されたリンクも境界確認する。
            path = self._resolve_path(filepath)
            path.write_text(content, encoding="utf-8")
            # 書き込みに成功した場合は、ワークスペース相対パスを返す
            return WriteFileResponse(
                status="success",
                filepath=path.relative_to(self.root).as_posix(),
            )
        except ValueError:
            # 絶対パスは拒否し、失敗理由を返す
            return WriteFileResponse(
                status="error",
                filepath=filepath,
                error=FilesystemError(
                    code="absolute_path_not_allowed",
                    message=f"{filepath} is an absolute path",
                ),
            )
        except PermissionError:
            # ワークスペース外への解決は拒否し、失敗理由を返す
            return WriteFileResponse(
                status="error",
                filepath=filepath,
                error=FilesystemError(
                    code="permission_denied",
                    message=f"{filepath} resolves outside the workspace",
                ),
            )