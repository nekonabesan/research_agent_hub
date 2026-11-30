"""
make mcp-test-file tests/unit/service/test_document_exruct_service.py
"""

import hashlib
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from research_agent_mcp.models.common import ToolError
from research_agent_mcp.models.document import (
    DocumentPackageData,
    DocumentPackageResponse,
)
from research_agent_mcp.services.document_exruct_service import (
    DocumentExructService,
)


class TestDocumentExructService(unittest.TestCase):

    @patch.object(
        DocumentExructService,
        "_convert_with_docling",
    )
    def test_document_exruct(
        self,
        mock_convert,
    ) -> None:

        mock_convert.return_value = {
            "status": "success",
            "processing_time": 1.23,
            "document": {
                "md_content": "# Title\n\nBody",
                "json_content": {
                    "body": [
                        {
                            "label": "section_header",
                            "level": 1,
                            "text": "Introduction",
                            "page_no": 1,
                        }
                    ]
                },
                "text_content": "Title Body",
            },
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            # テスト用のPDFファイルを作成する
            sample_file = Path(tmpdir) / "sample.pdf"
            sample_file.write_bytes(b"dummy pdf content")
            # DoclingサービスのURLを指定して変換サービスを初期化する
            service = DocumentExructService(docling_url="http://docling:5001")
            # PDFファイルを変換し、データパッケージを生成する
            result = service.document_exruct(
                file_path=str(sample_file),
                workspace_dir=tmpdir,
            )
            # 変換結果と保存されたデータパッケージを検証する
            self.assertEqual(result.status, "success")
            datapackage = result.data.datapackage
            assert type(datapackage) is dict
            self.assertEqual(datapackage["title"], "sample")
            self.assertEqual(datapackage["source_file"], "sample.pdf")
            # ファイルハッシュから決定論的なUUIDを導出する
            expected_hash = hashlib.sha256(sample_file.read_bytes()).hexdigest()
            # ファイルハッシュが一致することを確認する
            self.assertEqual(datapackage["hash_sha256"], expected_hash)
            # データパッケージ名は、ファイルハッシュから導出される決定論的なUUID
            expected_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, expected_hash))
            # データパッケージ名は、ファイルハッシュから導出される決定論的なUUID
            self.assertEqual(datapackage["name"], expected_uuid)
            # 出力先ディレクトリは、データパッケージ名と同じUUIDで特定できる
            output_dir = (Path(tmpdir) / expected_uuid)
            # 変換結果とデータパッケージが出力先ディレクトリに保存されていることを確認する
            self.assertTrue((output_dir / "document.json").exists())
            self.assertTrue((output_dir / "document.md").exists())
            self.assertTrue((output_dir / "document.txt").exists())
            self.assertTrue((output_dir / "datapackage.json").exists())
            # 保存されたデータパッケージのタイトル、リソース数、アウトラインを検証する
            saved_datapackage = json.loads(
                (output_dir / "datapackage.json").read_text(encoding="utf-8")
            )
            # 保存されたデータパッケージのタイトルが一致することを確認する
            self.assertEqual(
                saved_datapackage["title"],
                "sample",
            )
            # 保存されたデータパッケージのリソース数が一致することを確認する
            self.assertEqual(len(saved_datapackage["resources"]), 3)
            # 保存されたデータパッケージのアウトラインが一致することを確認する
            self.assertEqual(saved_datapackage["outline"][0]["title"], "Introduction")

    @patch.object(
        DocumentExructService,
        "_convert_with_docling",
    )
    def test_document_exruct_cache(
        self,
        mock_convert,
    ) -> None:

        mock_convert.return_value = {
            "status": "success",
            "processing_time": 1.23,
            "document": {
                "md_content": "# Title",
                "json_content": {},
                "text_content": "Title",
            },
        }

        with tempfile.TemporaryDirectory() as tmpdir:

            sample_file = Path(tmpdir) / "sample.pdf"

            sample_file.write_bytes(
                b"dummy pdf content"
            )

            service = DocumentExructService(
                docling_url="http://docling:5001"
            )

            first = service.document_exruct(
                file_path=str(sample_file),
                workspace_dir=tmpdir,
            )

            second = service.document_exruct(
                file_path=str(sample_file),
                workspace_dir=tmpdir,
            )

            assert type(first) is DocumentPackageResponse
            self.assertEqual(first.data.status, "success")

            assert type(second) is DocumentPackageResponse
            self.assertEqual(second.data.status, "cached")

            self.assertEqual(mock_convert.call_count, 1)

    def test_document_exruct_file_not_found(
        self,
    ) -> None:

        service = DocumentExructService(
            docling_url="http://docling:5001"
        )

        with self.assertRaises(
            FileNotFoundError
        ):
            service.document_exruct(
                file_path="/not/exist.pdf"
            )