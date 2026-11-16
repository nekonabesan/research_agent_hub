from pathlib import Path

import pytest

from research_agent_mcp.services.filesystem_service import (
    FilesystemService,
)


def test_write_file(tmp_path: Path) -> None:
    service = FilesystemService(tmp_path)

    result = service.write_file("nested/test.txt", "hello")

    assert result == "nested/test.txt"
    assert (tmp_path / result).read_text(encoding="utf-8") == "hello"


def test_read_file(tmp_path: Path) -> None:
    (tmp_path / "test.txt").write_text("hello", encoding="utf-8")
    service = FilesystemService(tmp_path)

    result = service.read_file("test.txt")

    assert result == "hello"


def test_list_files(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("a")
    (tmp_path / "b.txt").write_text("b")
    service = FilesystemService(tmp_path)

    result = service.list_files()

    assert result == ["a.txt", "b.txt"]


def test_rejects_absolute_path(tmp_path: Path) -> None:
    service = FilesystemService(tmp_path)

    with pytest.raises(ValueError, match="Absolute paths"):
        service.read_file(str(tmp_path / "secret.txt"))


def test_rejects_parent_traversal(tmp_path: Path) -> None:
    service = FilesystemService(tmp_path)

    with pytest.raises(PermissionError, match="outside"):
        service.read_file("../secret.txt")


def test_rejects_symlink_outside_root(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    (workspace / "escape.txt").symlink_to(outside)
    service = FilesystemService(workspace)

    with pytest.raises(PermissionError, match="outside"):
        service.read_file("escape.txt")


def test_write_rejects_symlink_outside_root(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (workspace / "escape").symlink_to(outside, target_is_directory=True)
    service = FilesystemService(workspace)

    with pytest.raises(PermissionError, match="outside"):
        service.write_file("escape/created.txt", "secret")

    assert not (outside / "created.txt").exists()


def test_list_files_returns_sorted_names(tmp_path: Path) -> None:
    (tmp_path / "b.txt").write_text("b")
    (tmp_path / "a.txt").write_text("a")
    service = FilesystemService(tmp_path)

    result = service.list_files(".")

    assert result == ["a.txt", "b.txt"]