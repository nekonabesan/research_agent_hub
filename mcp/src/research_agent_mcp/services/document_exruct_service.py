import hashlib
import httpx
import json
import logging
import uuid
import pandas as pd

from pathlib import Path
from typing import Any

from research_agent_mcp.config.settings import Settings
from research_agent_mcp.models.common import ToolError
from research_agent_mcp.models.document import (
    DocumentPackageData,
    DocumentPackageResponse,
)

logger = logging.getLogger(__name__)

class DocumentExructService:
    """
    Docling Serve APIを利用してDocument Packageを生成する
    """

    def __init__(
        self, 
        docling_url: str
    ) -> None:
        self.docling_url = docling_url.rstrip("/")
        self.settings = Settings()

    def document_exruct(
        self,
        file_path: str,
        workspace_dir: str = Settings().workspace_root + "/documents",
    ) -> DocumentPackageResponse:
        # ファイル内容のハッシュからUUIDを生成し、同一内容の文書をキャッシュする
        src = Path(file_path).resolve()
        # 存在確認を先に行い、存在しない場合はハッシュ計算時の例外を避ける
        if not src.exists():
            raise FileNotFoundError(
                f"指定されたファイルが見つかりません: {src}"
            )
        # 同一内容のファイルは同じUUIDとなり、既存の出力を再利用できる
        file_hash = hashlib.sha256(
            src.read_bytes()
        ).hexdigest()
        # UUID5は同じ名前空間とハッシュから常に同じUUIDを生成する
        doc_uuid = str(
            uuid.uuid5(uuid.NAMESPACE_DNS, file_hash)
        )
        # 出力先をUUIDで分け、同一内容の文書の成果物を再利用する
        out_dir = (Path(workspace_dir).resolve() / doc_uuid)
        # 画像などの抽出アセットを保存するディレクトリ
        assets_dir = out_dir / "assets"
        # キャッシュがあればDoclingへの変換リクエストを省略する
        datapackage_path = (out_dir / "datapackage.json")
        # 既存のdatapackageがあれば、変換を省略してキャッシュを返す
        if datapackage_path.exists():
            cached_meta = json.loads(
                datapackage_path.read_text(encoding="utf-8")
            )
            # 同一内容の文書は変換済みのdatapackageを再利用する
            return DocumentPackageResponse(
                status="success",
                data=DocumentPackageData(
                    document_id=doc_uuid,
                    status="cached",
                    output_dir=str(out_dir),
                    datapackage=None,
                    cache_hit=True,
                    reason=None,
                    filepath=None,
                    error=None,
                ),
                error=None,
            )
        # 変換後のアセットを保存するディレクトリを作成する
        assets_dir.mkdir(parents=True, exist_ok=True)
        # Docling Serve APIで文書を変換する
        payload = self._convert_with_docling(src)
        # 変換結果からMarkdown、JSON、テキストを取り出す
        document = payload["document"]
        # Doclingの出力形式ごとにデフォルト値を設定し、欠けている項目を補う
        markdown_content = document.get("md_content", "") or ""
        # JSONとテキストも同様に、欠けている場合は空の値を補う
        json_content = document.get("json_content", {}) or {}
        # テキストも欠けている場合は空文字列を補う
        text_content = document.get("text_content", "") or ""
        # 変換結果をJSON、Markdown、テキストとして保存する
        (out_dir / "document.json").write_text(
            json.dumps(
                json_content,
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        # Markdownとテキストも同様に、UTF-8で保存する
        (out_dir / "document.md").write_text(
            markdown_content,
            encoding="utf-8",
        )
        # テキストもUTF-8で保存する
        (out_dir / "document.txt").write_text(
            text_content,
            encoding="utf-8",
        )
        # datapackageに登録するリソースの一覧を作成する
        resources = [
            {
                "name": "canonical",
                "path": "document.json",
                "format": "json",
                "mediatype": "application/json",
            },
            {
                "name": "markdown",
                "path": "document.md",
                "format": "md",
                "mediatype": "text/markdown",
            },
            {
                "name": "text",
                "path": "document.txt",
                "format": "txt",
                "mediatype": "text/plain",
            },
        ]
        # Excelファイルの場合は、各シートを追加のリソースとして登録する
        if src.suffix.lower() in {
            ".xlsx",
            ".xls",
        }:
            resources.extend(
                self._extract_excel_sheets(src, assets_dir)
            )
        # JSONから文書のアウトラインを抽出する
        outline = self._extract_outline_from_json(json_content)
        # 文書のメタデータとリソース一覧をまとめてdatapackageを作成する
        datapackage = {
            "profile": "data-package",
            "name": doc_uuid,
            "title": src.stem,
            "source_file": src.name,
            "hash_sha256": file_hash,
            "outline": outline,
            "resources": resources,
            "processing_time": payload.get("processing_time"),
        }
        # datapackageをUTF-8で保存する
        datapackage_path.write_text(
            json.dumps(
                datapackage,
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        # 作成したdatapackageと出力先を返す
        return DocumentPackageResponse(
            status="success",
            data=DocumentPackageData(
                document_id=doc_uuid,
                status="success",
                output_dir=str(out_dir),
                datapackage=datapackage,
                cache_hit=False,
                reason=None,
                filepath=None,
                error=None,
            ),
            error=None,
        )

    def _convert_with_docling(
        self,
        src: Path,
    ) -> dict[str, Any]:
        # Doclingの変換APIにファイルを送信し、MarkdownとJSONを取得する
        url = (
            f"{self.docling_url}"
            "/v1/convert/file"
        )
        # ファイルを開き、MarkdownとJSONの両形式を指定して変換APIに送信する
        with src.open("rb") as fp:
            # 同じファイルを2つの形式で要求するため、to_formatsをリストで指定する
            files = {"files": (src.name, fp, "application/octet-stream")}
            # 同じファイルを2つの形式で要求するため、to_formatsをリストで指定する
            data = [
                ("to_formats", "md"),
                ("to_formats", "json"),
                ("do_formula_enrichment", "true"),
            ]
            # 同じファイルを2つの形式で要求するため、to_formatsをリストで指定する
            with httpx.Client(timeout=self.settings.llm_timeout_seconds) as client:
                logger.warning("files=%s", files)
                logger.warning("data=%s", data)
                response = client.post(
                    url=url,
                    files=files,
                    data=data,
                )
                logger.warning("response=%s", response)
        # HTTPエラーを例外として扱う
        response.raise_for_status()
        # 変換結果のステータスを確認し、成功または部分成功以外は例外とする
        payload = response.json()
        # 成功と部分成功を許容し、それ以外のステータスは例外とする
        status = payload.get("status")
        logger.warning("payload.status=%s", payload.get("status"))
        # 変換に失敗した場合は、取得したペイロードを含む例外を送出する
        if status not in {"success", "partial_success"}:
            raise RuntimeError(f"Docling conversion failed: {payload}")
        # 変換結果のペイロードを呼び出し元に返す
        return payload

    def _extract_outline_from_json(
        self,
        json_content: dict[str, Any],
    ) -> list[dict[str, Any]]:
        # JSON内の辞書とリストを走査し、セクション見出しの情報を抽出する
        outline: list[dict[str, Any]] = []
        # ネストした辞書やリストを走査するためのスタックを初期化する
        stack: list[Any] = [json_content]
        # 辞書のlabelまたはtypeにsectionを含む項目を見出しとして抽出する
        while stack:
            # 辞書のlabelまたはtypeを確認し、sectionを含む項目を見出しとして抽出する
            node = stack.pop()
            # 辞書のlabelまたはtypeにsectionを含む項目を見出しとして抽出する
            if isinstance(node, dict):
                # labelを優先し、なければtypeを使って見出しを判定する
                label = (
                    node.get("label")
                    or node.get("type")
                    or ""
                )
                # sectionを含む項目からレベル、タイトル、ページ番号を抽出する
                if (isinstance(label, str) and "section" in label.lower()):
                    # 見出しのレベル、タイトル、ページ番号を抽出する
                    outline.append(
                        {
                            "level": node.get("level", 1),
                            "title": node.get("text", ""),
                            "page": node.get("page_no"),
                        }
                    )
                # 子要素も走査対象に追加する
                stack.extend(node.values())
            elif isinstance(node, list):
                # リストの要素も走査対象に追加する
                stack.extend(node)
        # 抽出した見出しの一覧を呼び出し元に返す
        return outline

    def _extract_excel_sheets(
        self,
        excel_path: Path,
        assets_dir: Path,
    ) -> list[dict[str, Any]]:
        # 各シートをCSVに変換し、リソース情報を呼び出し元に返す
        sheet_resources: list[dict[str, Any]] = []
        # Excelファイルを開き、シート名を順に処理する
        excel_file = pd.ExcelFile(excel_path)
        # シート名をファイル名に使えるように整形し、CSVとして保存する
        for idx, sheet_name in enumerate(excel_file.sheet_names, start=1):
            # シート名のスラッシュをアンダースコアに置き換え、連番を付けてファイル名を作る
            safe_name = (
                f"sheet_{idx:02d}_{sheet_name}"
                .replace("/", "_")
            )
            # シート名をCSVファイル名に変換する
            csv_name = (f"{safe_name}.csv")
            # シートをCSVに変換し、assetsディレクトリに保存する
            df = excel_file.parse(sheet_name)
            # シート名をタイトルに、CSVファイルのパスと形式をリソース情報に追加する
            df.to_csv(assets_dir / csv_name, index=False)
            # シート名をタイトルに、CSVファイルのパスと形式をリソース情報に追加する
            sheet_resources.append(
                {
                    "name": safe_name,
                    "title": str(sheet_name),
                    "path": (f"assets/{csv_name}"),
                    "format": "csv",
                    "mediatype": "text/csv",
                }
            )
        # 変換したシートのリソース情報を呼び出し元に返す
        return sheet_resources