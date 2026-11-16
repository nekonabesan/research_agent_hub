from pathlib import Path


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
            raise ValueError("Absolute paths are not allowed")

        # resolve()により既存のシンボリックリンクもたどってから境界を確認する。
        resolved = (self.root / candidate).resolve()
        if not resolved.is_relative_to(self.root):
            raise PermissionError("Path is outside the configured filesystem root")
        return resolved

    def list_files(self, directory: str = ".") -> list[str]:
        """ワークスペース相対のディレクトリにある項目名をソートして返す。"""
        path = self._resolve_path(directory)
        if not path.exists():
            raise FileNotFoundError(f"{directory} does not exist")
        if not path.is_dir():
            raise NotADirectoryError(f"{directory} is not a directory")

        return sorted(item.name for item in path.iterdir())

    def read_file(self, filepath: str) -> str:
        """ワークスペース相対のファイルをUTF-8で読み込む。"""
        path = self._resolve_path(filepath)
        if not path.exists():
            raise FileNotFoundError(f"{filepath} does not exist")
        if not path.is_file():
            raise IsADirectoryError(f"{filepath} is not a file")

        return path.read_text(encoding="utf-8")

    def write_file(self, filepath: str, content: str) -> str:
        """ワークスペース相対のファイルを書き込み、相対パスを返す。"""
        path = self._resolve_path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)

        # 親ディレクトリ作成後にもう一度解決し、作成されたリンクも境界確認する。
        path = self._resolve_path(filepath)
        path.write_text(content, encoding="utf-8")

        return path.relative_to(self.root).as_posix()