"""
make mcp-test-file tests/unit/service/test_container_filesystem_service.py
"""

from research_agent_mcp.services.container_filesystem_service import (
    ContainerFilesystemService,
)


class TestContainerFilesystemService:

    def test_container_filesystem_service(self):

        service = ContainerFilesystemService()

        #
        # workspace が存在すること
        #
        assert service.workspace_root_path.exists()

        #
        # documents 配下にダミーディレクトリを作成
        #
        document_id = "test_container_filesystem"

        document_dir = (
            service.workspace_root_path
            / "documents"
            / document_id
        )

        document_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        document_path = (
            document_dir
            / "document.md"
        )

        expected_text = (
            "# test\n"
            "container filesystem service\n"
        )

        document_path.write_text(
            expected_text,
            encoding="utf-8",
        )

        #
        # list_files で確認
        #
        result = service.list_files(
            "documents/test_container_filesystem"
        )

        assert result.status == "success"

        assert any(
            entry.name == "document.md"
            and entry.is_file
            for entry in result.entries
        )

        #
        # read_file(document_id)
        #
        read_result = service.read_file(
            document_id
        )

        assert read_result.status == "success"

        assert (
            read_result.content
            == expected_text
        )

    def test_file_not_found(self):

        service = ContainerFilesystemService()

        result = service.read_file(
            "not_exist_document"
        )

        assert result.status == "error"

        assert result.error is not None

        assert (
            result.error.code
            == "file_not_found"
        )

    def test_document_style_path(self):

        service = ContainerFilesystemService()

        document_id = (
            "6ddfb3da-0c3b-5fbe-951c-5169a8c62e6d"
        )

        document_dir = (
            service.workspace_root_path
            / "documents"
            / document_id
        )

        document_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        document_path = (
            document_dir
            / "document.md"
        )

        expected = (
            "model predictive control"
        )

        document_path.write_text(
            expected,
            encoding="utf-8",
        )

        result = service.read_file(
            document_id
        )

        assert result.status == "success"

        assert result.content == expected

        assert (
            result.filepath
            == f"documents/{document_id}/document.md"
        )