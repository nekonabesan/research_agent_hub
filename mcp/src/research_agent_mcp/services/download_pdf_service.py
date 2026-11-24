import os
import httpx
import uuid

from research_agent_mcp.config.settings import Settings
from research_agent_mcp.models.common import ToolError
from research_agent_mcp.models.pdf import DownloadPdfData


class DownloadPdfService:

    def __init__(self) -> None:
        self.settings = Settings()
        self.pdf_download_path = self.settings.pdf_download_path

    def download(
        self, 
        url: str,
    ) -> DownloadPdfData:
        """
        指定されたURLからPDFファイルをダウンロードし、指定ディレクトリに保存します。

        Args:
            url: ダウンロード元のURL。

        Returns:
            ダウンロード結果を含む辞書。
        """
        # ディレクトリが無ければ作成
        os.makedirs(self.pdf_download_path, exist_ok=True)
        try:
            # URLからPDFファイルをダウンロード
            with httpx.Client(
                timeout=30,
                headers={"User-Agent": ("research-agent-mcp/1.0")},
                follow_redirects=True,
            ) as client:
                response = client.get(url)
                #response.raise_for_status()
            # HTTPステータスコードが200以外の場合は失敗情報を返す
            if response.status_code != 200:
                return DownloadPdfData(
                    status="failed",
                    status_code=response.status_code,
                    url=url,
                    error=ToolError(
                        code=str(response.status_code),
                        message=f"http_{response.status_code}",
                    ),
                    filepath=None,
                )
            # bodyがPDFであることを確認
            content_type = response.headers.get("Content-Type", "")
            # Content-TypeにPDFが含まれておらず、URLも.pdfで終わらない場合はエラーを送出
            if ("pdf" not in content_type and not url.lower().endswith(".pdf")):
                return DownloadPdfData(
                    status="failed",
                    status_code=response.status_code,
                    url=url,
                    error=ToolError(
                        code=str(response.status_code),
                        message=(
                            f"invalid_content_type:"
                            f"{content_type}"
                        ),
                    ),
                    filepath=None,
                )
            # 同名ファイルの上書きを避けるため、UUIDを使ったファイル名にする
            filename = f"{uuid.uuid4().hex}.pdf"
            if not filename.lower().endswith(".pdf"):
                filename += ".pdf"
            # PDFファイルを保存
            filepath = os.path.join(self.pdf_download_path, filename)
            with open(filepath, "wb") as pdf_file:
                pdf_file.write(response.content)
            # 保存したPDFファイルのパスをリストで返す
            return DownloadPdfData(
                status="success",
                status_code=response.status_code,
                url=url,
                error=None,
                filepath=filepath,
            )
        except httpx.TimeoutException:
            # タイムアウト時は失敗情報を返す
            return DownloadPdfData(
                status="failed",
                status_code=None,
                url=url,
                error=ToolError(
                    code=None,
                    message="timeout",
                ),
                filepath=None,
            )

        except Exception as error:
            # その他のエラー時は失敗情報を返す
            return DownloadPdfData(
                status="failed",
                status_code=None,
                url=url,
                error=ToolError(
                    code=None,
                    message=str(error),
                ),
                filepath=None,
            )