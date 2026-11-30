import os
import uuid
import logging

from research_agent_mcp.config.settings import Settings
from research_agent_mcp.models.common import ToolError
from research_agent_mcp.models.pdf import DownloadPdfData
from research_agent_mcp.services.request.patchright_request_client import (
    PatchrightRequestClient,
)
from research_agent_mcp.services.request.camoufox_request_client import (
    CamoufoxRequestClient,
)
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)
from research_agent_mcp.services.utility.url_sanitizer import UrlSanitizer

logger = logging.getLogger(__name__)

class DownloadPdfService:

    def __init__(
        self,
        request_client: RequestClient | None = None,
    ) -> None:
        self.settings = Settings()
        self.pdf_download_path = self.settings.pdf_download_path
        self.url_sanitizer = UrlSanitizer()
        self.request_client = request_client or CamoufoxRequestClient()

    async def download(
        self,
        url: str,
    ) -> DownloadPdfData:
        """
        指定されたURLからPDFファイルをダウンロードし、指定ディレクトリに保存します。

        Args:
            url: ダウンロード元のURL。

        Returns:
            ダウンロード結果を含む DownloadPdfData。
        """
        os.makedirs(self.pdf_download_path, exist_ok=True)
        try:
            # URLをサニタイズ
            url = self.url_sanitizer.sanitize(url)
            logger.warning(
                "SANITIZED_URL=%r",
                url,
            )
            # PDFファイルをダウンロード
            response = await self.request_client.download(url)
            # ダウンロードが成功したかどうかを確認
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
            # Playwright/Patchrightは小文字キーを返すため、大小文字を無視してContent-Typeを取得
            headers_lower = {k.lower(): v for k, v in response.headers.items()}
            content_type = headers_lower.get("content-type", "")
            # Content-Typeを確認
            if "pdf" not in content_type.lower() and not url.lower().endswith(".pdf"):
                return DownloadPdfData(
                    status="failed",
                    status_code=response.status_code,
                    url=url,
                    error=ToolError(
                        code=str(response.status_code),
                        message=f"invalid_content_type:{content_type}",
                    ),
                    filepath=None,
                )
            # PDFファイルを保存
            filename = f"{uuid.uuid4().hex}.pdf"
            filepath = os.path.join(self.pdf_download_path, filename)
            with open(filepath, "wb") as pdf_file:
                pdf_file.write(response.content)
            # ダウンロードが成功した場合の処理
            return DownloadPdfData (
                status="success",
                status_code=response.status_code,
                url=url,
                error=None,
                filepath=filepath,
            )
        except RequestClientError as error:
            return DownloadPdfData(
                status="failed",
                status_code=None,
                url=url,
                error=ToolError(
                    code=str(error),
                    message=str(error),
                ),
                filepath=None,
            )

        except Exception as error:
            return DownloadPdfData(
                status="failed",
                status_code=None,
                url=url,
                error=ToolError(
                    code=str(error),
                    message=str(error),
                ),
                filepath=None,
            )
