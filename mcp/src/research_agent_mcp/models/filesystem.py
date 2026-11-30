from typing import Literal

from pydantic import BaseModel, Field


MAX_PATH_LENGTH = 4096
MAX_FILE_CONTENT_LENGTH = 1_000_000


FilesystemErrorCode = Literal[
    "file_not_found",
    "not_a_file",
    "not_a_directory",
    "absolute_path_not_allowed",
    "path_outside_root",
    "permission_denied",
    "filesystem_error",
    "unknown_error"
]


class FilesystemError(BaseModel):
    """
    LLM が判断可能なファイルシステムエラー。
    """
    code: FilesystemErrorCode = Field(
        description="エラー種別を示す機械判定用コード。"
    )
    message: str = Field(
        description="内部実装詳細を含まない説明。"
    )


class FileEntry(BaseModel):
    """
    ファイルまたはディレクトリのエントリ
    """
    name: str = Field(
        min_length=1,
        description="項目名。"
    )
    is_file: bool = Field(
        description="ファイルの場合は true。"
    )
    is_directory: bool = Field(
        description="ディレクトリの場合は true。"
    )


class ListFilesResponse(BaseModel):
    """
    list_files のレスポンス。
    """
    status: Literal["success", "error"]
    directory: str = Field(
        max_length=MAX_PATH_LENGTH,
        description="要求されたディレクトリ。"
    )
    entries: list[FileEntry] = Field(
        default_factory=list,
        description="取得できた項目一覧。"
    )
    error: FilesystemError | None = None


class ReadFileResponse(BaseModel):
    """
    read_file のレスポンス。
    """
    status: Literal["success", "error"]
    filepath: str = Field(
        max_length=MAX_PATH_LENGTH,
        description="要求されたファイルパス。"
    )
    content: str = Field(
        default="",
        max_length=MAX_FILE_CONTENT_LENGTH,
        description="ファイル内容。"
    )
    error: FilesystemError | None = None


class WriteFileResponse(BaseModel):
    """
    write_file のレスポンス。
    """
    status: Literal["success", "error"]
    filepath: str = Field(
        max_length=MAX_PATH_LENGTH,
        description="保存されたファイルパス。"
    )
    error: FilesystemError | None = None